package com.dcmod.installer;

import android.content.Context;
import android.os.Build;

import org.bouncycastle.jce.provider.BouncyCastleProvider;
import org.bouncycastle.x509.X509V3CertificateGenerator;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigInteger;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.PrivateKey;
import java.security.SecureRandom;
import java.security.Security;
import java.security.cert.Certificate;
import java.security.cert.CertificateFactory;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.Date;
import java.util.Enumeration;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipInputStream;

import javax.security.auth.x500.X500Principal;

import io.github.muntashirakon.adb.AbsAdbConnectionManager;
import io.github.muntashirakon.adb.AdbStream;
import io.github.muntashirakon.adb.android.AdbMdns;

/**
 * Built-in Android 11-16 Wireless Debugging client using official TLSv1.3 + SPAKE2 pairing
 * and raw binary `exec:tar -xf -` pipe (NO PTY, zero Ctrl-C/Ctrl-D stream truncation!)
 * to stream-extract any ZIP (including 9.1 GB ZIP64 Netdisk archives) directly into
 * /sdcard/Android/data/com.NextFloor.DestinyChild/files/.
 */
public class WirelessAdbHelper {
    public interface ExtractCallback {
        void onProgress(int fileCount, int totalFiles, String lastFile);
        boolean isCancelled();
    }

    public interface MdnsCallback {
        void onPairingPort(String host, int port);
        void onConnectPort(String host, int port);
    }

    private static volatile WirelessAdbHelper INSTANCE;

    private final Context appCtx;
    private final InternalManager mgr;
    private AdbMdns pairingMdns;
    private AdbMdns connectMdns;

    private volatile String discoveredPairHost = "127.0.0.1";
    private volatile int discoveredPairPort = -1;
    private volatile String discoveredConnHost = "127.0.0.1";
    private volatile int discoveredConnPort = -1;
    public static class GameDataStatus {
        public final int fileCount;
        public final boolean hasPack;
        public final boolean hasLoginAgreement;
        public final boolean permsOk;
        public final String summary;

        public GameDataStatus(int fileCount, boolean hasPack, boolean hasLoginAgreement, boolean permsOk, String summary) {
            this.fileCount = fileCount;
            this.hasPack = hasPack;
            this.hasLoginAgreement = hasLoginAgreement;
            this.permsOk = permsOk;
            this.summary = summary;
        }

        public boolean isCompleteAndReadable() {
            return hasPack && hasLoginAgreement && permsOk && fileCount >= 80000;
        }
    }

    private volatile GameDataStatus lastDataStatus = null;
    private volatile boolean verifiedWritable = false;

    public GameDataStatus getLastDataStatus() { return lastDataStatus; }

    public static synchronized WirelessAdbHelper get(Context ctx) {
        if (INSTANCE == null) {
            INSTANCE = new WirelessAdbHelper(ctx.getApplicationContext());
        }
        return INSTANCE;
    }

    private WirelessAdbHelper(Context ctx) {
        this.appCtx = ctx;
        this.mgr = new InternalManager(ctx);
        this.mgr.setApi(Build.VERSION.SDK_INT);
        this.mgr.setTimeout(120, TimeUnit.SECONDS);
    }

    public String getDiscoveredPairHost() { return discoveredPairHost; }
    public int getDiscoveredPairPort() { return discoveredPairPort; }
    public String getDiscoveredConnHost() { return discoveredConnHost; }
    public int getDiscoveredConnPort() { return discoveredConnPort; }

    public void clearStalePorts() {
        discoveredConnPort = -1;
        verifiedWritable = false;
    }

    public boolean isConnected() {
        try {
            return verifiedWritable && mgr.isConnected();
        } catch (Exception e) {
            return false;
        }
    }

    public synchronized void startMdnsDiscovery(final MdnsCallback cb) {
        stopMdnsDiscovery();
        pairingMdns = new AdbMdns(appCtx, AdbMdns.SERVICE_TYPE_TLS_PAIRING, new AdbMdns.OnAdbDaemonDiscoveredListener() {
            @Override
            public void onPortChanged(InetAddress hostAddress, int port) {
                if (port > 0) {
                    discoveredPairHost = hostAddress != null ? hostAddress.getHostAddress() : "127.0.0.1";
                    discoveredPairPort = port;
                    if (cb != null) cb.onPairingPort(discoveredPairHost, port);
                }
            }
        });
        connectMdns = new AdbMdns(appCtx, AdbMdns.SERVICE_TYPE_TLS_CONNECT, new AdbMdns.OnAdbDaemonDiscoveredListener() {
            @Override
            public void onPortChanged(InetAddress hostAddress, int port) {
                if (port > 0) {
                    discoveredConnHost = hostAddress != null ? hostAddress.getHostAddress() : "127.0.0.1";
                    discoveredConnPort = port;
                    if (cb != null) cb.onConnectPort(discoveredConnHost, port);
                }
            }
        });
        try { pairingMdns.start(); } catch (Exception ignored) {}
        try { connectMdns.start(); } catch (Exception ignored) {}
    }

    public synchronized void stopMdnsDiscovery() {
        if (pairingMdns != null) {
            try { pairingMdns.stop(); } catch (Exception ignored) {}
            pairingMdns = null;
        }
        if (connectMdns != null) {
            try { connectMdns.stop(); } catch (Exception ignored) {}
            connectMdns = null;
        }
    }

    public boolean pair(String host, int port, String pairingCode) throws Exception {
        String h = (host == null || host.trim().isEmpty()) ? "127.0.0.1" : host.trim();
        String code = pairingCode == null ? "" : pairingCode.replaceAll("\\s+", "");
        if (port <= 0 || port > 65535) throw new IOException("配对端口无效：" + port);
        if (code.length() < 6) throw new IOException("请输入完整的 6 位无线调试配对码");
        boolean ok = mgr.pair(h, port, code);
        if (ok) {
            // Reset stale cached connect port so fresh mDNS connect port is discovered cleanly
            clearStalePorts();
        }
        return ok;
    }

    public boolean connectAndVerify(String host, int port, String gamePkg) throws Exception {
        verifiedWritable = false;
        Exception lastErr = null;
        for (int attempt = 0; attempt < 2; attempt++) {
            try {
                try { mgr.disconnect(); } catch (Exception ignored) {}
                boolean ok;
                if (port > 0 && port <= 65535 && attempt == 0) {
                    String h = (host == null || host.trim().isEmpty()) ? "127.0.0.1" : host.trim();
                    ok = mgr.connect(h, port);
                } else if (discoveredConnPort > 0 && attempt == 0) {
                    ok = mgr.connect(discoveredConnHost, discoveredConnPort);
                } else {
                    ok = mgr.connectTls(appCtx, 8000L);
                    if (!ok) ok = mgr.autoConnect(appCtx, 6000L);
                }
                if (ok) {
                    String probe = runExec("mkdir -p /sdcard/Android/data/" + gamePkg
                            + "/files && chmod 777 /sdcard/Android/data/" + gamePkg
                            + " /sdcard/Android/data/" + gamePkg
                            + "/files 2>/dev/null || true; touch /sdcard/Android/data/" + gamePkg
                            + "/files/.dc_adb_ok && rm -f /sdcard/Android/data/" + gamePkg
                            + "/files/.dc_adb_ok && echo DC_ADB_READY");
                    if (probe != null && probe.contains("DC_ADB_READY")) {
                        verifiedWritable = true;
                        // Automatically repair Android 11-16 shell-created subdir permissions (2770 -> 0777)
                        // if game resources already exist on disk!
                        try {
                            lastDataStatus = repairAndVerifyGameData(gamePkg);
                        } catch (Exception ignored) {}
                        return true;
                    }
                }
            } catch (Exception e) {
                lastErr = e;
                if (attempt == 0) {
                    clearStalePorts();
                    try { Thread.sleep(1200); } catch (InterruptedException ignored) {}
                }
            }
        }
        if (lastErr != null) throw lastErr;
        return false;
    }

    /**
     * Discover large resource ZIPs across common & Netdisk private folders via ADB UID 2000
     * (can read /sdcard/BaiduNetdisk/pan_upload and /sdcard/Android/data/com.baidu.netdisk!).
     */
    public java.util.List<String> findRemoteZipsViaAdb() {
        java.util.List<String> out = new java.util.ArrayList<>();
        if (!isConnected()) return out;
        try {
            String cmd = "for d in /sdcard/Download /sdcard/BaiduNetdisk /sdcard/QuarkDownloads /sdcard/Quark "
                    + "/sdcard/Android/data/com.baidu.netdisk /sdcard/Android/data/com.quark.browser; do "
                    + "[ -d \"$d\" ] && find \"$d\" -maxdepth 6 -type f -name '*.zip' -size +50M 2>/dev/null; "
                    + "done";
            String res = runExec(cmd);
            if (res != null) {
                for (String ln : res.split("\\r?\\n")) {
                    String p = ln.trim();
                    if (!p.isEmpty() && p.endsWith(".zip") && !out.contains(p)) {
                        String low = p.toLowerCase(java.util.Locale.US);
                        if (low.contains("dc_base_") || low.contains("dc_mod_patch_")
                                || low.contains("天命之子") || low.contains("destiny") || low.contains("pan_upload")) {
                            out.add(p);
                        }
                    }
                }
            }
        } catch (Exception ignored) {}
        return out;
    }

    /**
     * Fix Android 11-16 shell-created subdirectory permissions!
     * When ADB UID 2000 (shell) creates subdirs inside /sdcard/Android/data/<pkg>/files,
     * Android sets mode 2770 (drwxrws--- shell:ext_data_rw), which denies EACCES to the game app
     * (u0_aXXX is NOT in ext_data_rw!). Making dirs 0777 and files 0666 guarantees full read/write.
     */
    public void fixGameDirPermissions(String gamePkg) throws Exception {
        if (!isConnected()) throw new IOException("无线调试未连接");
        final String pkgDir = "/sdcard/Android/data/" + gamePkg;
        final String dstDir = pkgDir + "/files";
        String cmd = "chmod 777 '" + pkgDir + "' '" + dstDir + "' 2>/dev/null || true; "
                + "find '" + dstDir + "' -type d -exec chmod 777 {} + 2>/dev/null || true; "
                + "find '" + dstDir + "' -type f -exec chmod 666 {} + 2>/dev/null || true; "
                + "echo DC_PERMS_FIXED";
        runExec(cmd);
    }

    /**
     * Verify core files exist AND core subdirectories are world-traversable (other +rx) so the
     * game app UID (u0_aXXX) can actually read ux/default/login_agreement.mvd and all assets!
     */
    public GameDataStatus verifyGameDataReadable(String gamePkg) throws Exception {
        if (!isConnected()) throw new IOException("无线调试未连接");
        final String dstDir = "/sdcard/Android/data/" + gamePkg + "/files";
        String cmd = "DST='" + dstDir + "'; "
                + "HP=0; [ -s \"$DST/pack.pck\" ] && HP=1; "
                + "HL=0; [ -s \"$DST/ux/default/login_agreement.mvd\" ] && HL=1; "
                + "PO=1; "
                + "for d in ux ux/default asset bgm effect sound stage ui ux_default; do "
                + "  if [ -d \"$DST/$d\" ]; then "
                + "    m=$(ls -ld \"$DST/$d\" | cut -c 8-10); "
                + "    case \"$m\" in r*x) ;; *) PO=0 ;; esac; "
                + "  fi; "
                + "done; "
                + "FC=0; [ -d \"$DST\" ] && FC=$(find \"$DST\" -type f 2>/dev/null | wc -l); "
                + "echo \"DC_STAT pack=$HP login=$HL perms=$PO files=$FC\"";
        String out = runExec(cmd);
        int fileCount = 0;
        boolean hasPack = false, hasLogin = false, permsOk = false;
        if (out != null) {
            for (String ln : out.split("\\r?\\n")) {
                if (ln.contains("DC_STAT ")) {
                    for (String tok : ln.trim().split("\\s+")) {
                        if (tok.startsWith("pack=")) hasPack = "1".equals(tok.substring(5));
                        else if (tok.startsWith("login=")) hasLogin = "1".equals(tok.substring(6));
                        else if (tok.startsWith("perms=")) permsOk = "1".equals(tok.substring(6));
                        else if (tok.startsWith("files=")) {
                            try { fileCount = Integer.parseInt(tok.substring(6).trim()); } catch (Exception ignored) {}
                        }
                    }
                }
            }
        }
        String summary = "files=" + fileCount + " pack=" + hasPack + " login=" + hasLogin + " perms=" + permsOk;
        GameDataStatus st = new GameDataStatus(fileCount, hasPack, hasLogin, permsOk, summary);
        lastDataStatus = st;
        return st;
    }

    /** Repair permissions if game files already exist, then return verified readability status. */
    public GameDataStatus repairAndVerifyGameData(String gamePkg) throws Exception {
        if (!isConnected()) throw new IOException("无线调试未连接");
        final String dstDir = "/sdcard/Android/data/" + gamePkg + "/files";
        String hasAny = runExec("[ -f '" + dstDir + "/pack.pck' ] || [ -d '" + dstDir + "/ux' ] && echo HAS_DATA || echo NO_DATA");
        if (hasAny != null && hasAny.contains("HAS_DATA")) {
            fixGameDirPermissions(gamePkg);
        }
        return verifyGameDataReadable(gamePkg);
    }

    /**
     * Extract a ZIP directly on-device via ADB UID 2000 when Java File API cannot read it
     * (e.g. inside /sdcard/Android/data/com.baidu.netdisk/files/...).
     */
    public int extractRemoteZipDirectly(String remoteZipPath, String gamePkg, ExtractCallback cb) throws Exception {
        if (!isConnected()) throw new IOException("无线调试未连接");
        // Refuse Android toybox unzip on >= 3.8 GB ZIP64 archives because toybox truncates past 4 GB!
        String szOut = runExec("stat -c %s " + shQuote(remoteZipPath) + " 2>/dev/null || echo 0");
        long remoteLen = 0L;
        if (szOut != null) {
            try { remoteLen = Long.parseLong(szOut.trim().split("\\s+")[0]); } catch (Exception ignored) {}
        }
        if (remoteLen >= 3_800_000_000L) {
            File localFile = new File(remoteZipPath);
            if (localFile.isFile() && localFile.canRead()) {
                return extractZipFile(localFile, gamePkg, cb);
            }
            throw new IOException("检测到 9.1 GB 大压缩包位于网盘私有目录，请先点顶部「允许访问手机文件」，或用「直接挑选文件」选中该压缩包安装！");
        }

        final String dstDir = "/sdcard/Android/data/" + gamePkg + "/files";
        runExec("mkdir -p '" + dstDir + "' && chmod 777 '/sdcard/Android/data/" + gamePkg + "' '" + dstDir + "' 2>/dev/null || true");
        String cmd = "unzip -o " + shQuote(remoteZipPath) + " -d " + shQuote(dstDir) + " 2>&1";
        int count = 0;
        StringBuilder tailErr = new StringBuilder();
        try (AdbStream stream = mgr.openStream("exec:sh -c " + shQuote(cmd));
             java.io.BufferedReader br = new java.io.BufferedReader(new java.io.InputStreamReader(stream.openInputStream(), StandardCharsets.UTF_8))) {
            try {
                String line;
                while ((line = br.readLine()) != null) {
                    if (cb != null && cb.isCancelled()) break;
                    if (line.contains("inflating:") || line.contains("extracting:")) {
                        count++;
                        if (cb != null && (count % 40 == 0)) {
                            cb.onProgress(count, 0, line.trim());
                        }
                    } else if (tailErr.length() < 800) {
                        tailErr.append(line).append('\n');
                    }
                }
            } catch (IOException eof) {
                // libadb-android AdbStream.read() throws IOException("Stream closed.") on normal EOF!
                if (eof.getMessage() == null || !eof.getMessage().contains("Stream closed")) {
                    throw eof;
                }
            }
        }
        // If archive had a top-level files/ directory, move its contents up cleanly
        runExec("if [ -d '" + dstDir + "/files' ] && [ -f '" + dstDir + "/files/pack.pck' ]; then cp -af '" + dstDir + "/files/.' '" + dstDir + "/' && rm -rf '" + dstDir + "/files'; fi");
        fixGameDirPermissions(gamePkg);
        if (count == 0 && tailErr.length() > 0) {
            throw new IOException("解压未成功：" + tailErr.toString().trim());
        }
        return count;
    }

    /** Run a command over ADB `exec:` (raw pipe, no PTY), treating libadb's "Stream closed." as normal EOF. */
    public String runExec(String cmd) throws Exception {
        if (!mgr.isConnected()) {
            throw new IOException("无线调试未连接，请先完成配对与连接");
        }
        String wrapped = "sh -c " + shQuote(cmd);
        try (AdbStream stream = mgr.openStream("exec:" + wrapped);
             InputStream is = stream.openInputStream()) {
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            try {
                int n;
                while ((n = is.read(buf)) != -1) {
                    bos.write(buf, 0, n);
                }
            } catch (IOException eof) {
                // libadb-android AdbStream.read() throws IOException("Stream closed.") when command exits!
                if (eof.getMessage() == null || !eof.getMessage().contains("Stream closed")) {
                    throw eof;
                }
            }
            return bos.toString("UTF-8");
        }
    }

    public void writeConfigTxt(String gamePkg, String serverAddr, String patchHost) throws Exception {
        String safeAddr = serverAddr.replace("'", "");
        String safePatch = patchHost.replace("'", "");
        String pkgDir = "/sdcard/Android/data/" + gamePkg;
        String dir = pkgDir + "/files";
        String cmd = "mkdir -p '" + dir + "' && chmod 777 '" + pkgDir + "' '" + dir
                + "' 2>/dev/null || true; printf '{\\n\"server_addr\":\"" + safeAddr
                + "\",\\n\"patch_addr\":\"" + safePatch + "\"\\n}\\n' > '" + dir
                + "/config.txt' && chmod 666 '" + dir + "/config.txt' 2>/dev/null || true";
        runExec(cmd);
    }

    /**
     * Extract any local ZIP file straight into /sdcard/Android/data/<gamePkg>/files/:
     * 1) First tries native on-device `unzip -o` via ADB UID 2000 (0 bytes piped over stdin,
     *    5x faster, physically immune to `Stream closed`!).
     * 2) Automatically falls back to Java ZipFile -> strictly-chunked `exec:tar -xf -`
     *    (guaranteed <= maxData per WRTE so libadb-android never violates ADB flow control!).
     */
    public int extractZipFile(File zipFile, String gamePkg, ExtractCallback cb) throws Exception {
        if (!isConnected()) {
            throw new IOException("无线调试连接已断开，请先点绿色「一键重连」按钮");
        }
        // Fast path: native on-device C unzip ONLY for < 3.8 GB standard ZIP32 archives!
        // Android toybox unzip truncates > 4 GB ZIP64 archives (leaving ux/ files past 4 GB missing).
        if (zipFile.length() < 3_800_000_000L) {
            try {
                int nativeCnt = extractRemoteZipDirectly(zipFile.getAbsolutePath(), gamePkg, cb);
                if (nativeCnt > 0) {
                    return nativeCnt;
                }
            } catch (Exception ignored) {
                if (cb != null && cb.isCancelled()) return 0;
                if (!isConnected()) {
                    try { connectAndVerify("127.0.0.1", -1, gamePkg); } catch (Exception ignored2) {}
                }
            }
        }

        final String dstDir = "/sdcard/Android/data/" + gamePkg + "/files";
        runExec("mkdir -p '" + dstDir + "' && chmod 777 '/sdcard/Android/data/" + gamePkg + "' '" + dstDir + "' 2>/dev/null || true");

        int extracted = 0;
        final StringBuilder outBuf = new StringBuilder();
        try (ZipFile zf = new ZipFile(zipFile)) {
            final int totalEntries = zf.size();
            String tarCmd = "sh -c " + shQuote("umask 0000; tar -xf - -C '" + dstDir + "' 2>&1 && echo DC_TAR_DONE");
            try (AdbStream stream = mgr.openStream("exec:" + tarCmd)) {
                final InputStream is = stream.openInputStream();
                Thread drainer = new Thread(new Runnable() {
                    @Override
                    public void run() {
                        try {
                            byte[] b = new byte[4096];
                            int n;
                            while ((n = is.read(b)) != -1) {
                                if (outBuf.length() < 2000) {
                                    outBuf.append(new String(b, 0, n, StandardCharsets.UTF_8));
                                }
                            }
                        } catch (Exception ignored) {}
                    }
                }, "dc-adb-tar-drain");
                drainer.start();

                int safeChunk = 65536;
                try { safeChunk = Math.max(4096, Math.min(262144, mgr.getAdbConnection().getMaxData())); } catch (Exception ignored) {}
                byte[] copyBuf = new byte[Math.min(65536, safeChunk)];
                byte[] padBuf = new byte[512];
                java.util.HashSet<String> emittedDirs = new java.util.HashSet<>();
                try (OutputStream bos = new BufferedOutputStream(new SafeAdbOutputStream(stream, safeChunk), safeChunk)) {
                    Enumeration<? extends ZipEntry> en = zf.entries();
                    while (en.hasMoreElements()) {
                        if (cb != null && cb.isCancelled()) break;
                        ZipEntry entry = en.nextElement();
                        if (entry.isDirectory()) continue;

                        String name = normalizeZipPath(entry.getName());
                        if (name == null) continue;

                        long size = entry.getSize();
                        if (size < 0) continue;

                        emitTarParentDirs(bos, emittedDirs, name);
                        writeTarEntryHeader(bos, name, size, (byte) '0', 0666L);
                        long remaining = size;
                        try (InputStream eis = zf.getInputStream(entry)) {
                            while (remaining > 0) {
                                int n = eis.read(copyBuf, 0, (int) Math.min(copyBuf.length, remaining));
                                if (n == -1) break;
                                bos.write(copyBuf, 0, n);
                                remaining -= n;
                            }
                        }
                        while (remaining > 0) {
                            int z = (int) Math.min(padBuf.length, remaining);
                            bos.write(padBuf, 0, z);
                            remaining -= z;
                        }
                        int rem512 = (int) (size % 512L);
                        if (rem512 != 0) bos.write(padBuf, 0, 512 - rem512);

                        extracted++;
                        if (cb != null && (extracted % 50 == 0 || extracted == totalEntries)) {
                            cb.onProgress(extracted, totalEntries, name);
                        }
                    }
                    // Two 512-byte zero blocks signal clean tar EOF so `tar` flushes and exits with DC_TAR_DONE
                    bos.write(padBuf, 0, 512);
                    bos.write(padBuf, 0, 512);
                    bos.flush();
                }
                // Wait up to 120s for tar to finish flushing all files to flash storage!
                try { drainer.join(120000); } catch (InterruptedException ignored) {}
            }
        }

        if (extracted == 0 && outBuf.length() > 0) {
            throw new IOException("解压管道报错: " + outBuf.toString().trim());
        }
        // ALWAYS fix all directory/file permissions (2770 -> 0777/0666) so game UID can traverse every subdir!
        if (cb == null || !cb.isCancelled()) {
            fixGameDirPermissions(gamePkg);
        }
        // For full single-archive bundle (> 5 GB), strictly verify late-archive UI file AND world-readable perms!
        if (zipFile.length() > 5_000_000_000L && (cb == null || !cb.isCancelled())) {
            GameDataStatus st = verifyGameDataReadable(gamePkg);
            if (!st.hasPack || !st.hasLoginAgreement || !st.permsOk) {
                throw new IOException("完整包校验未通过（" + st.summary + "），请保持前台重新点一次安装");
            }
        }
        return extracted;
    }

    /**
     * Extract a content:// ZIP InputStream (from file picker) straight into Android/data via `exec:tar -xf -`.
     * Spills unknown-size entries to a tiny cache file so even large .pck files never OOM.
     */
    public int extractZipStream(InputStream rawZipIs, String gamePkg, ExtractCallback cb) throws Exception {
        if (!isConnected()) {
            throw new IOException("无线调试连接已断开，请先点绿色「一键重连」按钮");
        }
        final String dstDir = "/sdcard/Android/data/" + gamePkg + "/files";
        runExec("mkdir -p '" + dstDir + "' && chmod 777 '/sdcard/Android/data/" + gamePkg + "' '" + dstDir + "' 2>/dev/null || true");

        int extracted = 0;
        final StringBuilder errBuf = new StringBuilder();
        File spillFile = new File(appCtx.getCacheDir(), ".dc_tar_spill.tmp");
        String tarCmd = "sh -c " + shQuote("umask 0000; tar -xf - -C '" + dstDir + "' 2>&1 && echo DC_TAR_DONE");
        try (AdbStream stream = mgr.openStream("exec:" + tarCmd)) {
            final InputStream is = stream.openInputStream();
            Thread drainer = new Thread(new Runnable() {
                @Override
                public void run() {
                    try {
                        byte[] b = new byte[4096];
                        int n;
                        while ((n = is.read(b)) != -1) {
                            if (errBuf.length() < 2000) {
                                errBuf.append(new String(b, 0, n, StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored) {}
                }
            }, "dc-adb-tar-drain");
            drainer.start();

            int safeChunk = 65536;
            try { safeChunk = Math.max(4096, Math.min(262144, mgr.getAdbConnection().getMaxData())); } catch (Exception ignored) {}
            byte[] copyBuf = new byte[Math.min(65536, safeChunk)];
            byte[] padBuf = new byte[512];
            java.util.HashSet<String> emittedDirs = new java.util.HashSet<>();
            try (OutputStream bos = new BufferedOutputStream(new SafeAdbOutputStream(stream, safeChunk), safeChunk);
                 ZipInputStream zis = new ZipInputStream(rawZipIs)) {
                ZipEntry entry;
                while ((entry = zis.getNextEntry()) != null) {
                    if (cb != null && cb.isCancelled()) break;
                    if (entry.isDirectory()) { zis.closeEntry(); continue; }
                    String name = normalizeZipPath(entry.getName());
                    if (name == null) { zis.closeEntry(); continue; }

                    emitTarParentDirs(bos, emittedDirs, name);
                    long size = entry.getSize();
                    if (size >= 0) {
                        writeTarEntryHeader(bos, name, size, (byte) '0', 0666L);
                        long remaining = size;
                        while (remaining > 0) {
                            int n = zis.read(copyBuf, 0, (int) Math.min(copyBuf.length, remaining));
                            if (n == -1) break;
                            bos.write(copyBuf, 0, n);
                            remaining -= n;
                        }
                        while (remaining > 0) {
                            int z = (int) Math.min(padBuf.length, remaining);
                            bos.write(padBuf, 0, z);
                            remaining -= z;
                        }
                        int rem512 = (int) (size % 512L);
                        if (rem512 != 0) bos.write(padBuf, 0, 512 - rem512);
                    } else {
                        long actualLen = 0L;
                        try (BufferedOutputStream sf = new BufferedOutputStream(new FileOutputStream(spillFile), 65536)) {
                            int n;
                            while ((n = zis.read(copyBuf)) != -1) {
                                sf.write(copyBuf, 0, n);
                                actualLen += n;
                            }
                        }
                        writeTarEntryHeader(bos, name, actualLen, (byte) '0', 0666L);
                        try (BufferedInputStream sfIn = new BufferedInputStream(new FileInputStream(spillFile), 65536)) {
                            int n;
                            while ((n = sfIn.read(copyBuf)) != -1) {
                                bos.write(copyBuf, 0, n);
                            }
                        }
                        int rem512 = (int) (actualLen % 512L);
                        if (rem512 != 0) bos.write(padBuf, 0, 512 - rem512);
                    }

                    extracted++;
                    if (cb != null && (extracted % 50 == 0)) {
                        cb.onProgress(extracted, 0, name);
                    }
                    zis.closeEntry();
                }
                bos.write(padBuf, 0, 512);
                bos.write(padBuf, 0, 512);
                bos.flush();
            } finally {
                spillFile.delete();
            }
            try { drainer.join(120000); } catch (InterruptedException ignored) {}
        }

        if (extracted == 0 && errBuf.length() > 0) {
            throw new IOException("解压管道报错: " + errBuf.toString().trim());
        }
        if (cb == null || !cb.isCancelled()) {
            fixGameDirPermissions(gamePkg);
        }
        return extracted;
    }

    /** Ensures every single AdbStream.write() is strictly <= maxChunk so libadb-android always waits for OKAY. */
    private static class SafeAdbOutputStream extends OutputStream {
        private final AdbStream stream;
        private final int maxChunk;

        SafeAdbOutputStream(AdbStream stream, int maxChunk) {
            this.stream = stream;
            this.maxChunk = Math.max(4096, maxChunk);
        }

        @Override
        public void write(int b) throws IOException {
            write(new byte[]{(byte) b}, 0, 1);
        }

        @Override
        public void write(byte[] b, int off, int len) throws IOException {
            while (len > 0) {
                int chunk = Math.min(len, maxChunk);
                stream.write(b, off, chunk);
                off += chunk;
                len -= chunk;
            }
        }

        @Override
        public void flush() throws IOException {
            stream.flush();
        }

        @Override
        public void close() throws IOException {
            try { stream.flush(); } catch (Exception ignored) {}
        }
    }

    private static String normalizeZipPath(String raw) {
        if (raw == null) return null;
        String name = raw.replace('\\', '/');
        while (name.startsWith("/")) name = name.substring(1);
        if (name.startsWith("files/")) name = name.substring(6);
        if (name.isEmpty() || name.contains("..")) return null;
        return name;
    }

    private static String shQuote(String s) {
        return "'" + s.replace("'", "'\"'\"'") + "'";
    }

    /** Emit explicit 0777 directory headers so toybox tar never leaves implicit 2770 shell-only subdirs. */
    private static void emitTarParentDirs(OutputStream out, java.util.Set<String> created, String entryPath) throws IOException {
        int slash = entryPath.indexOf('/');
        while (slash > 0) {
            String dir = entryPath.substring(0, slash + 1);
            if (created.add(dir)) {
                writeTarEntryHeader(out, dir, 0L, (byte) '5', 0777L);
            }
            slash = entryPath.indexOf('/', slash + 1);
        }
    }

    private static void writeTarEntryHeader(OutputStream out, String path, long size, byte typeFlag, long mode) throws IOException {
        byte[] pathBytes = path.getBytes(StandardCharsets.UTF_8);
        if (pathBytes.length > 100) {
            byte[] longPayload = new byte[pathBytes.length + 1];
            System.arraycopy(pathBytes, 0, longPayload, 0, pathBytes.length);
            byte[] lhdr = buildTarHeaderBlock("././@LongLink".getBytes(StandardCharsets.US_ASCII), longPayload.length, (byte) 'L', 0644L);
            out.write(lhdr);
            out.write(longPayload);
            int rem = longPayload.length % 512;
            if (rem != 0) out.write(new byte[512 - rem]);
            byte[] truncated = new byte[100];
            System.arraycopy(pathBytes, 0, truncated, 0, 100);
            out.write(buildTarHeaderBlock(truncated, size, typeFlag, mode));
        } else {
            out.write(buildTarHeaderBlock(pathBytes, size, typeFlag, mode));
        }
    }

    private static byte[] buildTarHeaderBlock(byte[] nameBytes, long size, byte typeFlag, long mode) {
        byte[] hdr = new byte[512];
        System.arraycopy(nameBytes, 0, hdr, 0, Math.min(100, nameBytes.length));
        putOctal(hdr, 100, 8, mode);
        putOctal(hdr, 108, 8, 0L);
        putOctal(hdr, 116, 8, 0L);
        putOctal(hdr, 124, 12, size);
        putOctal(hdr, 136, 12, System.currentTimeMillis() / 1000L);
        for (int i = 148; i < 156; i++) hdr[i] = ' ';
        hdr[156] = typeFlag;
        byte[] magic = "ustar\0".getBytes(StandardCharsets.US_ASCII);
        System.arraycopy(magic, 0, hdr, 257, 6);
        hdr[263] = '0';
        hdr[264] = '0';

        long sum = 0;
        for (int i = 0; i < 512; i++) sum += (hdr[i] & 0xFF);
        putOctal(hdr, 148, 7, sum);
        hdr[155] = ' ';
        return hdr;
    }

    private static void putOctal(byte[] buf, int offset, int length, long value) {
        String oct = Long.toOctalString(value);
        int digits = length - 1;
        while (oct.length() < digits) oct = "0" + oct;
        if (oct.length() > digits) oct = oct.substring(oct.length() - digits);
        byte[] b = oct.getBytes(StandardCharsets.US_ASCII);
        System.arraycopy(b, 0, buf, offset, digits);
        buf[offset + digits] = 0;
    }

    @SuppressWarnings("deprecation")
    private static class InternalManager extends AbsAdbConnectionManager {
        private final byte[] keyPkcs8Bytes;
        private final Certificate certificate;

        InternalManager(Context ctx) {
            File keyFile = new File(ctx.getFilesDir(), "dc_adb_key.pk8");
            File certFile = new File(ctx.getFilesDir(), "dc_adb_cert.der");
            byte[] loadedKey = null;
            Certificate cert = null;
            try {
                if (keyFile.exists() && certFile.exists()) {
                    loadedKey = readAll(keyFile);
                    // Validate private key decodes cleanly
                    KeyFactory.getInstance("RSA").generatePrivate(new PKCS8EncodedKeySpec(loadedKey));
                    try (FileInputStream fis = new FileInputStream(certFile)) {
                        cert = CertificateFactory.getInstance("X.509").generateCertificate(fis);
                    }
                }
            } catch (Exception ignored) {
                loadedKey = null;
                cert = null;
            }
            if (loadedKey == null || cert == null) {
                try {
                    if (Security.getProvider(BouncyCastleProvider.PROVIDER_NAME) == null) {
                        Security.addProvider(new BouncyCastleProvider());
                    }
                    KeyPairGenerator kpg = KeyPairGenerator.getInstance("RSA");
                    kpg.initialize(2048, new SecureRandom());
                    KeyPair kp = kpg.generateKeyPair();
                    PrivateKey pk = kp.getPrivate();
                    loadedKey = pk.getEncoded();

                    X509V3CertificateGenerator gen = new X509V3CertificateGenerator();
                    X500Principal dn = new X500Principal("CN=DestinyChildInstaller");
                    gen.setSerialNumber(BigInteger.valueOf(System.currentTimeMillis()));
                    gen.setIssuerDN(dn);
                    gen.setSubjectDN(dn);
                    gen.setNotBefore(new Date(System.currentTimeMillis() - 86400000L));
                    gen.setNotAfter(new Date(System.currentTimeMillis() + 3650L * 86400000L));
                    gen.setPublicKey(kp.getPublic());
                    gen.setSignatureAlgorithm("SHA256withRSA");
                    cert = gen.generate(pk);

                    try (FileOutputStream fos = new FileOutputStream(keyFile)) {
                        fos.write(loadedKey);
                    }
                    try (FileOutputStream fos = new FileOutputStream(certFile)) {
                        fos.write(cert.getEncoded());
                    }
                } catch (Exception e) {
                    throw new RuntimeException("Failed to initialize ADB RSA keypair", e);
                }
            }
            this.keyPkcs8Bytes = loadedKey;
            this.certificate = cert;
        }

        private static byte[] readAll(File f) throws IOException {
            try (FileInputStream fis = new FileInputStream(f); ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
                byte[] b = new byte[4096];
                int n;
                while ((n = fis.read(b)) != -1) bos.write(b, 0, n);
                return bos.toByteArray();
            }
        }

        @Override
        protected PrivateKey getPrivateKey() {
            // Always decode a fresh PrivateKey instance so AdbConnection.close() -> KeyPair.destroy()
            // can never invalidate our reusable key on Android 14-16!
            try {
                return KeyFactory.getInstance("RSA").generatePrivate(new PKCS8EncodedKeySpec(keyPkcs8Bytes));
            } catch (Exception e) {
                throw new RuntimeException(e);
            }
        }

        @Override
        protected Certificate getCertificate() { return certificate; }

        @Override
        protected String getDeviceName() { return "DestinyChildInstaller"; }
    }
}
