package com.dcmod.installer;

import android.content.Context;
import android.os.Build;

import org.bouncycastle.jce.provider.BouncyCastleProvider;
import org.bouncycastle.x509.X509V3CertificateGenerator;

import java.io.BufferedInputStream;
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
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

import javax.security.auth.x500.X500Principal;

import io.github.muntashirakon.adb.AbsAdbConnectionManager;
import io.github.muntashirakon.adb.AdbStream;
import io.github.muntashirakon.adb.android.AdbMdns;

/**
 * Built-in Android 11-16 Wireless Debugging client using official TLSv1.3 + SPAKE2 pairing
 * and local loopback ADB shell (UID 2000) to stream-extract game files directly into
 * /sdcard/Android/data/com.NextFloor.DestinyChild/files/ without PC, Shizuku, or MT Manager.
 */
public class WirelessAdbHelper {
    public interface ExtractCallback {
        void onProgress(int fileCount, String lastFile);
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
    private volatile boolean verifiedWritable = false;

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
        this.mgr.setTimeout(15, TimeUnit.SECONDS);
    }

    public String getDiscoveredPairHost() { return discoveredPairHost; }
    public int getDiscoveredPairPort() { return discoveredPairPort; }
    public String getDiscoveredConnHost() { return discoveredConnHost; }
    public int getDiscoveredConnPort() { return discoveredConnPort; }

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
        return mgr.pair(h, port, code);
    }

    public boolean connectAndVerify(String host, int port, String gamePkg) throws Exception {
        verifiedWritable = false;
        boolean ok;
        if (port > 0 && port <= 65535) {
            String h = (host == null || host.trim().isEmpty()) ? "127.0.0.1" : host.trim();
            ok = mgr.connect(h, port);
        } else if (discoveredConnPort > 0) {
            ok = mgr.connect(discoveredConnHost, discoveredConnPort);
        } else {
            ok = mgr.connectTls(appCtx, 8000L);
            if (!ok) {
                ok = mgr.autoConnect(appCtx, 6000L);
            }
        }
        if (!ok) return false;
        String probe = runShell("mkdir -p /sdcard/Android/data/" + gamePkg + "/files && touch /sdcard/Android/data/" + gamePkg + "/files/.dc_adb_ok && rm -f /sdcard/Android/data/" + gamePkg + "/files/.dc_adb_ok && echo DC_ADB_READY");
        verifiedWritable = probe != null && probe.contains("DC_ADB_READY");
        return verifiedWritable;
    }

    public String runShell(String cmd) throws Exception {
        if (!mgr.isConnected()) {
            throw new IOException("无线调试未连接，请先完成配对与连接");
        }
        try (AdbStream stream = mgr.openStream("shell:" + cmd);
             InputStream is = stream.openInputStream()) {
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) != -1) {
                bos.write(buf, 0, n);
            }
            return bos.toString("UTF-8");
        }
    }

    public void writeConfigTxt(String gamePkg, String serverAddr, String patchHost) throws Exception {
        String safeAddr = serverAddr.replace("'", "");
        String safePatch = patchHost.replace("'", "");
        String dir = "/sdcard/Android/data/" + gamePkg + "/files";
        String cmd = "mkdir -p '" + dir + "' && printf '{\\n\"server_addr\":\"" + safeAddr
                + "\",\\n\"patch_addr\":\"" + safePatch + "\"\\n}\\n' > '" + dir + "/config.txt'";
        runShell(cmd);
    }

    /**
     * Stream-extract any ZIP (including 9.1 GB ZIP64 archives and content:// URIs) straight into
     * /sdcard/Android/data/<gamePkg>/files/ via `adb shell tar -xf - -C <destDir>` with ZERO temp copy!
     */
    public int extractZipFile(File zipFile, String gamePkg, ExtractCallback cb) throws Exception {
        try (InputStream is = new BufferedInputStream(new FileInputStream(zipFile), 131072)) {
            return extractZipStream(is, gamePkg, cb);
        }
    }

    public int extractZipStream(InputStream rawZipIs, String gamePkg, ExtractCallback cb) throws Exception {
        if (!isConnected()) {
            throw new IOException("无线调试连接已断开，请先重新连接无线调试");
        }
        final String dstDir = "/sdcard/Android/data/" + gamePkg + "/files";
        runShell("mkdir -p '" + dstDir + "'");

        // Stream POSIX ustar tar entries over localhost ADB directly into Android's built-in /system/bin/tar
        int extracted = 0;
        final StringBuilder stderrBuf = new StringBuilder();
        try (AdbStream stream = mgr.openStream("shell:tar -xf - -C '" + dstDir + "' 2>&1")) {
            final InputStream is = stream.openInputStream();
            Thread drainer = new Thread(new Runnable() {
                @Override
                public void run() {
                    try {
                        byte[] b = new byte[4096];
                        int n;
                        while ((n = is.read(b)) != -1) {
                            if (stderrBuf.length() < 2000) {
                                stderrBuf.append(new String(b, 0, n, StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored) {
                    }
                }
            }, "dc-adb-tar-drain");
            drainer.start();

            OutputStream rawOut = stream.openOutputStream();
            try (ZipInputStream zis = new ZipInputStream(rawZipIs)) {
                byte[] copyBuf = new byte[65536];
                byte[] padBuf = new byte[512];
                ByteArrayOutputStream memBuf = new ByteArrayOutputStream(131072);

                ZipEntry entry;
                while ((entry = zis.getNextEntry()) != null) {
                    if (cb != null && cb.isCancelled()) break;
                    String name = entry.getName().replace('\\', '/');
                    while (name.startsWith("/")) name = name.substring(1);
                    if (name.startsWith("files/")) name = name.substring(6);
                    if (name.isEmpty() || name.contains("..")) {
                        zis.closeEntry();
                        continue;
                    }
                    if (entry.isDirectory()) {
                        zis.closeEntry();
                        continue;
                    }

                    long size = entry.getSize();
                    if (size >= 0) {
                        writeTarEntryHeader(rawOut, name, size);
                        long remaining = size;
                        while (remaining > 0) {
                            int n = zis.read(copyBuf, 0, (int) Math.min(copyBuf.length, remaining));
                            if (n == -1) break;
                            rawOut.write(copyBuf, 0, n);
                            remaining -= n;
                        }
                        if (remaining > 0) {
                            // Pad unexpected short read cleanly so tar stream stays aligned
                            while (remaining > 0) {
                                int z = (int) Math.min(padBuf.length, remaining);
                                rawOut.write(padBuf, 0, z);
                                remaining -= z;
                            }
                        }
                        int rem512 = (int) (size % 512L);
                        if (rem512 != 0) rawOut.write(padBuf, 0, 512 - rem512);
                    } else {
                        // Unknown ZIP entry size (data descriptor): buffer file in memory (typically small or moderate)
                        memBuf.reset();
                        int n;
                        while ((n = zis.read(copyBuf)) != -1) {
                            memBuf.write(copyBuf, 0, n);
                        }
                        byte[] data = memBuf.toByteArray();
                        writeTarEntryHeader(rawOut, name, data.length);
                        rawOut.write(data);
                        int rem512 = data.length % 512;
                        if (rem512 != 0) rawOut.write(padBuf, 0, 512 - rem512);
                    }

                    extracted++;
                    if (cb != null && (extracted % 25 == 0)) {
                        cb.onProgress(extracted, name);
                    }
                    zis.closeEntry();
                }

                // Write two 512-byte zero blocks to end tar archive cleanly
                rawOut.write(padBuf, 0, 512);
                rawOut.write(padBuf, 0, 512);
                rawOut.flush();
            } finally {
                try { rawOut.close(); } catch (Exception ignored) {}
            }
            try { drainer.join(10000); } catch (InterruptedException ignored) {}
        }

        if (extracted == 0 && stderrBuf.length() > 0) {
            throw new IOException("ADB tar 解压失败: " + stderrBuf.toString().trim());
        }
        return extracted;
    }

    /** Write standard POSIX ustar header (with GNU LongLink support for paths > 100 bytes). */
    private static void writeTarEntryHeader(OutputStream out, String path, long size) throws IOException {
        byte[] pathBytes = path.getBytes(StandardCharsets.UTF_8);
        if (pathBytes.length > 100) {
            // GNU LongLink ('L') header for paths longer than 100 bytes
            byte[] longPayload = new byte[pathBytes.length + 1];
            System.arraycopy(pathBytes, 0, longPayload, 0, pathBytes.length);
            byte[] lhdr = buildTarHeaderBlock("././@LongLink".getBytes(StandardCharsets.US_ASCII), longPayload.length, (byte) 'L');
            out.write(lhdr);
            out.write(longPayload);
            int rem = longPayload.length % 512;
            if (rem != 0) out.write(new byte[512 - rem]);
            byte[] truncated = new byte[100];
            System.arraycopy(pathBytes, 0, truncated, 0, 100);
            out.write(buildTarHeaderBlock(truncated, size, (byte) '0'));
        } else {
            out.write(buildTarHeaderBlock(pathBytes, size, (byte) '0'));
        }
    }

    private static byte[] buildTarHeaderBlock(byte[] nameBytes, long size, byte typeFlag) {
        byte[] hdr = new byte[512];
        System.arraycopy(nameBytes, 0, hdr, 0, Math.min(100, nameBytes.length));
        putOctal(hdr, 100, 8, 0666L);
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
        private final PrivateKey privateKey;
        private final Certificate certificate;

        InternalManager(Context ctx) {
            File keyFile = new File(ctx.getFilesDir(), "dc_adb_key.pk8");
            File certFile = new File(ctx.getFilesDir(), "dc_adb_cert.der");
            PrivateKey pk = null;
            Certificate cert = null;
            try {
                if (keyFile.exists() && certFile.exists()) {
                    byte[] kBytes = readAll(keyFile);
                    pk = KeyFactory.getInstance("RSA").generatePrivate(new PKCS8EncodedKeySpec(kBytes));
                    try (FileInputStream fis = new FileInputStream(certFile)) {
                        cert = CertificateFactory.getInstance("X.509").generateCertificate(fis);
                    }
                }
            } catch (Exception ignored) {
                pk = null;
                cert = null;
            }
            if (pk == null || cert == null) {
                try {
                    if (Security.getProvider(BouncyCastleProvider.PROVIDER_NAME) == null) {
                        Security.addProvider(new BouncyCastleProvider());
                    }
                    KeyPairGenerator kpg = KeyPairGenerator.getInstance("RSA");
                    kpg.initialize(2048, new SecureRandom());
                    KeyPair kp = kpg.generateKeyPair();
                    pk = kp.getPrivate();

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
                        fos.write(pk.getEncoded());
                    }
                    try (FileOutputStream fos = new FileOutputStream(certFile)) {
                        fos.write(cert.getEncoded());
                    }
                } catch (Exception e) {
                    throw new RuntimeException("Failed to initialize ADB RSA keypair", e);
                }
            }
            this.privateKey = pk;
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
        protected PrivateKey getPrivateKey() { return privateKey; }

        @Override
        protected Certificate getCertificate() { return certificate; }

        @Override
        protected String getDeviceName() { return "DestinyChildInstaller"; }
    }
}
