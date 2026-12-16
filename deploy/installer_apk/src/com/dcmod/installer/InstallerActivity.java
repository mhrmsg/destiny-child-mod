package com.dcmod.installer;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.RandomAccessFile;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

public class InstallerActivity extends Activity {
    private static final String GAME_PKG = "com.NextFloor.DestinyChild";
    private static final String GAME_APK_URL = "https://res.example.com/destiny-child-2.9.5.apk";
    private static final String MANIFEST_PRIMARY = "https://dc.example.com/api/datapack/manifest";
    private static final String MANIFEST_FALLBACK = "https://res.example.com/manifest.json";
    private static final String DEFAULT_SERVER_ADDR = "https://dc.example.com/GameServer/";
    private static final String STATE_FILE = ".dc_r2_installed.json";
    private static final int REQ_PERM = 1001;

    private Handler ui;
    private TextView envBadge;
    private TextView statusTv;
    private TextView detailTv;
    private TextView logTv;
    private ProgressBar progressBar;
    private Button btnAction;
    private Button btnInstallGame;
    private Button btnPerm;
    private Button btnLaunch;

    private volatile boolean working = false;
    private volatile boolean cancelled = false;
    private final StringBuilder logBuf = new StringBuilder();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        ui = new Handler(Looper.getMainLooper());
        buildUi();
        requestBasicPermsIfNeeded();
        refreshState();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!working) {
            refreshState();
        }
    }

    @Override
    protected void onDestroy() {
        cancelled = true;
        super.onDestroy();
    }

    private void buildUi() {
        float dp = getResources().getDisplayMetrics().density;
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(Color.parseColor("#0D0F18"));
        sv.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        int pad = (int) (20 * dp);
        root.setPadding(pad, (int) (32 * dp), pad, pad);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int cpad = (int) (20 * dp);
        card.setPadding(cpad, cpad, cpad, cpad);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor("#171B29"));
        bg.setCornerRadius(14 * dp);
        bg.setStroke((int) Math.max(1, 1.5f * dp), Color.parseColor("#4A3D24"));
        card.setBackground(bg);

        TextView title = new TextView(this);
        title.setText("天命之子 修改版 · 一键安装器");
        title.setTextColor(Color.parseColor("#F5C451"));
        title.setTextSize(20);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.CENTER);
        card.addView(title);

        TextView sub = new TextView(this);
        sub.setText("已内置纯净游戏本体 · 离线直装本体 + Cloudflare R2 断点续传资源（装完可卸载本安装器）");
        sub.setTextColor(Color.parseColor("#9BA6BE"));
        sub.setTextSize(12);
        sub.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams lpSub = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lpSub.topMargin = (int) (6 * dp);
        lpSub.bottomMargin = (int) (14 * dp);
        card.addView(sub, lpSub);

        envBadge = new TextView(this);
        envBadge.setTextColor(Color.parseColor("#D8E2F2"));
        envBadge.setTextSize(12.5f);
        envBadge.setPadding((int) (12 * dp), (int) (10 * dp), (int) (12 * dp), (int) (10 * dp));
        GradientDrawable badgeBg = new GradientDrawable();
        badgeBg.setColor(Color.parseColor("#101420"));
        badgeBg.setCornerRadius(8 * dp);
        badgeBg.setStroke(1, Color.parseColor("#2A3248"));
        envBadge.setBackground(badgeBg);
        LinearLayout.LayoutParams lpBadge = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lpBadge.bottomMargin = (int) (14 * dp);
        card.addView(envBadge, lpBadge);

        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setMax(1000);
        progressBar.setProgress(0);
        LinearLayout.LayoutParams lpPb = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, (int) (14 * dp));
        lpPb.bottomMargin = (int) (10 * dp);
        card.addView(progressBar, lpPb);

        statusTv = new TextView(this);
        statusTv.setText("准备就绪");
        statusTv.setTextColor(Color.parseColor("#EEF2FF"));
        statusTv.setTextSize(14);
        statusTv.setTypeface(Typeface.DEFAULT_BOLD);
        statusTv.setGravity(Gravity.CENTER);
        card.addView(statusTv);

        detailTv = new TextView(this);
        detailTv.setText("");
        detailTv.setTextColor(Color.parseColor("#92A0B8"));
        detailTv.setTextSize(12);
        detailTv.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams lpDt = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lpDt.topMargin = (int) (4 * dp);
        lpDt.bottomMargin = (int) (14 * dp);
        card.addView(detailTv, lpDt);

        btnPerm = makeBtn("先授予「所有文件访问权限」", "#3A4668", "#EEF2FF", dp);
        btnPerm.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                openAllFilesPermission();
            }
        });
        card.addView(btnPerm, btnLp(dp));

        btnInstallGame = makeBtn("步骤 1：一键安装内置《天命之子》游戏本体（免下载）", "#486194", "#FFFFFF", dp);
        btnInstallGame.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (!working) startInstallGameApk();
            }
        });
        card.addView(btnInstallGame, btnLp(dp));

        btnAction = makeBtn("一键下载并更新全部游戏资源", "#F5C451", "#181208", dp);
        btnAction.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (!working) startDownloadResources();
            }
        });
        card.addView(btnAction, btnLp(dp));

        btnLaunch = makeBtn("启动《天命之子》", "#2D9A62", "#FFFFFF", dp);
        btnLaunch.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                launchGame();
            }
        });
        card.addView(btnLaunch, btnLp(dp));

        logTv = new TextView(this);
        logTv.setTextColor(Color.parseColor("#7D8AA3"));
        logTv.setTextSize(11);
        logTv.setTypeface(Typeface.MONOSPACE);
        logTv.setPadding((int) (10 * dp), (int) (10 * dp), (int) (10 * dp), (int) (10 * dp));
        GradientDrawable logBg = new GradientDrawable();
        logBg.setColor(Color.parseColor("#0B0D14"));
        logBg.setCornerRadius(6 * dp);
        logTv.setBackground(logBg);
        LinearLayout.LayoutParams lpLog = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lpLog.topMargin = (int) (14 * dp);
        card.addView(logTv, lpLog);

        root.addView(card, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        sv.addView(root);
        setContentView(sv);
    }

    private Button makeBtn(String label, String bgHex, String fgHex, float dp) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextColor(Color.parseColor(fgHex));
        b.setTextSize(14);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setAllCaps(false);
        b.setMinimumHeight((int) (46 * dp));
        b.setPadding((int) (14 * dp), (int) (10 * dp), (int) (14 * dp), (int) (10 * dp));
        GradientDrawable d = new GradientDrawable();
        d.setColor(Color.parseColor(bgHex));
        d.setCornerRadius(8 * dp);
        b.setBackground(d);
        return b;
    }

    private LinearLayout.LayoutParams btnLp(float dp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = (int) (10 * dp);
        return lp;
    }

    private void requestBasicPermsIfNeeded() {
        if (Build.VERSION.SDK_INT >= 23 && Build.VERSION.SDK_INT < 30) {
            if (checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{
                        Manifest.permission.READ_EXTERNAL_STORAGE,
                        Manifest.permission.WRITE_EXTERNAL_STORAGE
                }, REQ_PERM);
            }
        }
    }

    private boolean hasAllFilesAccess() {
        if (Build.VERSION.SDK_INT >= 30) {
            return Environment.isExternalStorageManager();
        }
        if (Build.VERSION.SDK_INT >= 23) {
            return checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED;
        }
        return true;
    }

    private void openAllFilesPermission() {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                Intent i = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                i.setData(Uri.parse("package:" + getPackageName()));
                startActivity(i);
            } else {
                requestBasicPermsIfNeeded();
            }
        } catch (Exception e) {
            try {
                startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
            } catch (Exception ignored) {}
        }
    }

    private boolean isGameInstalled() {
        try {
            getPackageManager().getPackageInfo(GAME_PKG, 0);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private File getGameFilesDir() {
        return new File(Environment.getExternalStorageDirectory(), "Android/data/" + GAME_PKG + "/files");
    }

    private File getFallbackDownloadDir() {
        return new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "DestinyChildMod");
    }

    private boolean canWriteDirectlyToGameDir() {
        try {
            File dir = getGameFilesDir();
            if (!dir.exists()) dir.mkdirs();
            if (!dir.isDirectory()) return false;
            File probe = new File(dir, ".dc_write_probe");
            try (FileOutputStream fos = new FileOutputStream(probe)) {
                fos.write('1');
            }
            probe.delete();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private void appendLog(final String line) {
        ui.post(new Runnable() {
            @Override
            public void run() {
                if (logBuf.length() > 3500) {
                    logBuf.delete(0, 1200);
                }
                logBuf.append(line).append('\n');
                logTv.setText(logBuf.toString());
            }
        });
    }

    private void setUi(final String st, final String dt, final int permille) {
        ui.post(new Runnable() {
            @Override
            public void run() {
                statusTv.setText(st);
                detailTv.setText(dt);
                if (permille >= 0) {
                    progressBar.setIndeterminate(false);
                    progressBar.setProgress(Math.max(0, Math.min(1000, permille)));
                } else {
                    progressBar.setIndeterminate(true);
                }
            }
        });
    }

    private void setButtonsEnabled(final boolean enabled) {
        ui.post(new Runnable() {
            @Override
            public void run() {
                btnAction.setEnabled(enabled);
                btnInstallGame.setEnabled(enabled);
                btnPerm.setEnabled(enabled);
                btnLaunch.setEnabled(enabled);
                btnAction.setAlpha(enabled ? 1.0f : 0.45f);
                btnInstallGame.setAlpha(enabled ? 1.0f : 0.45f);
                btnLaunch.setAlpha(enabled ? 1.0f : 0.45f);
            }
        });
    }

    private void refreshState() {
        boolean gameOk = isGameInstalled();
        boolean permOk = hasAllFilesAccess();
        boolean directOk = canWriteDirectlyToGameDir();
        boolean hasPack = new File(getGameFilesDir(), "pack.pck").exists();

        StringBuilder sb = new StringBuilder();
        sb.append("• 游戏本体 (2.9.5)：").append(gameOk ? "✅ 已安装" : "⬜ 未安装").append('\n');
        sb.append("• 文件权限：").append(permOk ? "✅ 已授予" : "⚠️ 建议先授权").append('\n');
        if (directOk) {
            sb.append("• 写入模式：✅ 直写游戏数据目录（全自动解压直进）\n");
        } else {
            sb.append("• 写入模式：📦 下载到 Download/DestinyChildMod（Android 11+ 系统限制直写 Android/data，下完后可用 MT管理器/ZArchiver 一键解压，或用电脑脚本一键推送）\n");
        }
        sb.append("• 本地核心资源：").append(hasPack ? "✅ 已检测到 pack.pck" : "⬜ 待下载完整资源");

        envBadge.setText(sb.toString());
        btnPerm.setVisibility((!directOk && !permOk) ? View.VISIBLE : View.GONE);
        btnInstallGame.setVisibility(gameOk ? View.GONE : View.VISIBLE);
        btnLaunch.setVisibility(gameOk ? View.VISIBLE : View.GONE);
        btnAction.setText(gameOk
                ? (hasPack ? "检查并更新最新游戏资源" : "步骤 2：一键下载并安装全部游戏资源")
                : "步骤 2：下载全部云端游戏资源（约 9.1 GB）");
    }

    private void startInstallGameApk() {
        working = true;
        setButtonsEnabled(false);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    File cacheDir = getExternalCacheDir();
                    if (cacheDir == null) cacheDir = getCacheDir();
                    if (!cacheDir.exists()) cacheDir.mkdirs();
                    File apkFile = new File(cacheDir, "destiny-child-2.9.5.apk");

                    boolean extractedFromAssets = false;
                    try (InputStream is = getAssets().open("destiny-child-2.9.5.apk")) {
                        setUi("正在释放内置游戏本体...", "离线释放中（50.4 MB），无需等待下载", -1);
                        appendLog("[APK] 正在释放内置 destiny-child-2.9.5.apk...");
                        File tmp = new File(cacheDir, "destiny-child-2.9.5.apk.tmp");
                        try (BufferedOutputStream bos = new BufferedOutputStream(new FileOutputStream(tmp), 131072)) {
                            byte[] buf = new byte[131072];
                            int n;
                            while ((n = is.read(buf)) != -1) {
                                if (cancelled) return;
                                bos.write(buf, 0, n);
                            }
                        }
                        if (apkFile.exists()) apkFile.delete();
                        tmp.renameTo(apkFile);
                        extractedFromAssets = apkFile.exists() && apkFile.length() > 50000000L;
                        appendLog(String.format(Locale.US, "[APK] 内置本体释放完成 (%.2f MB)", apkFile.length() / 1048576.0));
                    } catch (Exception assetErr) {
                        appendLog("[APK] 未检测到内置本体，回退从 R2 下载...");
                    }

                    if (!extractedFromAssets) {
                        downloadWithResume(GAME_APK_URL, apkFile, 0, "", 1, 1, "destiny-child-2.9.5.apk", 0, 52800000L);
                    }
                    appendLog("[APK] 正在呼起系统安装界面...");
                    setUi("请在系统弹窗中点击「安装」游戏本体", "安装完成后返回本应用，点击步骤 2 下载游戏资源", 1000);
                    ui.post(new Runnable() {
                        @Override
                        public void run() {
                            Uri uri = Uri.parse("content://" + ApkFileProvider.AUTHORITY + "/destiny-child-2.9.5.apk");
                            Intent intent = new Intent(Intent.ACTION_VIEW);
                            intent.setDataAndType(uri, "application/vnd.android.package-archive");
                            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                            startActivity(intent);
                        }
                    });
                } catch (Exception e) {
                    setUi("游戏本体准备失败", String.valueOf(e.getMessage()), 0);
                    appendLog("[ERR] " + e.getMessage());
                } finally {
                    working = false;
                    setButtonsEnabled(true);
                    ui.post(new Runnable() { @Override public void run() { refreshState(); } });
                }
            }
        }, "dc-apk-dl").start();
    }

    private void startDownloadResources() {
        working = true;
        setButtonsEnabled(false);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    boolean directOk = canWriteDirectlyToGameDir();
                    File targetDir = directOk ? getGameFilesDir() : getFallbackDownloadDir();
                    if (!targetDir.exists()) targetDir.mkdirs();

                    setUi("正在拉取云端资源清单...", "连接 dc.example.com", -1);
                    JSONObject manifest = fetchManifest();
                    String serverAddr = manifest.optString("server_addr", DEFAULT_SERVER_ADDR);
                    JSONArray parts = manifest.optJSONArray("parts");
                    if (parts == null || parts.length() == 0) {
                        throw new IOException("云端清单为空，请稍后重试");
                    }

                    JSONObject installed = loadState(targetDir);
                    List<JSONObject> todo = new ArrayList<>();
                    long totalTodo = 0L;
                    for (int i = 0; i < parts.length(); i++) {
                        JSONObject p = parts.getJSONObject(i);
                        String pid = p.getString("id");
                        String sha = p.optString("sha256", "");
                        long sz = p.optLong("size", 0L);
                        String curSha = installed.optString(pid, "");
                        if (!sha.isEmpty() && sha.equalsIgnoreCase(curSha)) {
                            if (!directOk && !new File(targetDir, p.getString("filename")).exists()) {
                                // zip was moved/deleted in fallback mode
                            } else if (directOk && pid.contains("patch") && !new File(targetDir, "pack.pck").exists()) {
                                // patch missing
                            } else {
                                continue;
                            }
                        }
                        todo.add(p);
                        totalTodo += Math.max(1L, sz);
                    }

                    if (todo.isEmpty()) {
                        if (directOk) writeConfigTxt(targetDir, serverAddr);
                        setUi("全部资源已是最新版本！", directOk ? "点击下方「启动《天命之子》」即可开玩" : "资源 ZIP 已在 Download/DestinyChildMod", 1000);
                        appendLog("[OK] 所有分包均已校验为最新。");
                        return;
                    }

                    long freeBytes = targetDir.getUsableSpace();
                    long maxPart = 0L;
                    for (JSONObject p : todo) maxPart = Math.max(maxPart, p.optLong("size", 0L));
                    long minNeed = Math.max(maxPart + 512L * 1024L * 1024L, totalTodo + 300L * 1024L * 1024L);
                    if (freeBytes > 0 && freeBytes < minNeed) {
                        throw new IOException(String.format(Locale.US,
                                "设备剩余空间不足：当前 %.2f GB，预计至少需 %.2f GB",
                                freeBytes / 1073741824.0, minNeed / 1073741824.0));
                    }

                    appendLog(String.format(Locale.US, "[Plan] 待下载 %d/%d 个分包 (%.1f MB) -> %s",
                            todo.size(), parts.length(), totalTodo / 1048576.0,
                            directOk ? "直写游戏目录" : "Download/DestinyChildMod"));

                    long doneBefore = 0L;
                    for (int idx = 0; idx < todo.size(); idx++) {
                        if (cancelled) return;
                        JSONObject p = todo.get(idx);
                        String pid = p.getString("id");
                        String fn = p.getString("filename");
                        String url = p.getString("url");
                        long sz = p.optLong("size", 0L);
                        String sha = p.optString("sha256", "");
                        File zipFile = directOk ? new File(targetDir, ".tmp_" + fn) : new File(targetDir, fn);

                        appendLog(String.format(Locale.US, "[%d/%d] 下载 %s (%.1f MB)...", idx + 1, todo.size(), fn, sz / 1048576.0));
                        downloadWithResume(url, zipFile, sz, sha, idx + 1, todo.size(), fn, doneBefore, totalTodo);
                        if (cancelled) return;

                        if (directOk) {
                            setUi(String.format(Locale.US, "正在解压分包 %d/%d (%s)...", idx + 1, todo.size(), fn),
                                    "请保持前台，解压完成后会自动清理临时压缩包", -1);
                            int extracted = extractZip(zipFile, targetDir, idx + 1, todo.size(), fn);
                            writeConfigTxt(targetDir, serverAddr);
                            zipFile.delete();
                            appendLog(String.format(Locale.US, "[%d/%d] 解压完成 (%d 文件)，已清理临时包", idx + 1, todo.size(), extracted));
                        } else {
                            appendLog(String.format(Locale.US, "[%d/%d] 校验通过已保存 -> %s", idx + 1, todo.size(), zipFile.getAbsolutePath()));
                        }

                        installed.put(pid, sha);
                        saveState(targetDir, installed);
                        doneBefore += Math.max(1L, sz);
                    }

                    if (directOk) {
                        writeConfigTxt(targetDir, serverAddr);
                        setUi("✅ 全部资源下载并解压完成！", "点击下方绿色按钮即可启动《天命之子》", 1000);
                        appendLog("[DONE] 全部就绪，可直接启动游戏！");
                    } else {
                        setUi("✅ 全部 7 个资源包已下载校验完成", "请用 MT管理器 / ZArchiver 将 Download/DestinyChildMod 内全部 ZIP 解压至 Android/data/com.NextFloor.DestinyChild/files/", 1000);
                    }
                } catch (Exception e) {
                    setUi("下载/解压中断（支持断点续传）", String.valueOf(e.getMessage()), 0);
                    appendLog("[ERR] " + e.getMessage());
                } finally {
                    working = false;
                    setButtonsEnabled(true);
                    ui.post(new Runnable() { @Override public void run() { refreshState(); } });
                }
            }
        }, "dc-res-dl").start();
    }

    private void launchGame() {
        try {
            Intent i = getPackageManager().getLaunchIntentForPackage(GAME_PKG);
            if (i == null) {
                setUi("尚未安装游戏本体", "请先点击下载并安装《天命之子》游戏本体", 0);
                return;
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            setUi("启动游戏失败", String.valueOf(e.getMessage()), 0);
        }
    }

    private void writeConfigTxt(File filesDir, String serverAddr) {
        try {
            String addr = (serverAddr != null && !serverAddr.trim().isEmpty()) ? serverAddr.trim() : DEFAULT_SERVER_ADDR;
            String content = "{\n\"server_addr\":\"" + addr + "\",\n\"patch_addr\":\"res.example.com\"\n}\n";
            try (FileOutputStream fos = new FileOutputStream(new File(filesDir, "config.txt"))) {
                fos.write(content.getBytes(StandardCharsets.UTF_8));
            }
        } catch (Exception ignored) {}
    }

    private JSONObject fetchManifest() throws Exception {
        Exception lastErr = null;
        for (String u : new String[]{MANIFEST_PRIMARY, MANIFEST_FALLBACK}) {
            try {
                HttpURLConnection conn = openConn(u, 0);
                try {
                    if (conn.getResponseCode() < 200 || conn.getResponseCode() >= 300) {
                        throw new IOException("HTTP " + conn.getResponseCode());
                    }
                    try (InputStream is = conn.getInputStream(); ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
                        byte[] buf = new byte[8192];
                        int n;
                        while ((n = is.read(buf)) != -1) bos.write(buf, 0, n);
                        JSONObject obj = new JSONObject(bos.toString("UTF-8"));
                        if (obj.has("datapack") && obj.optJSONObject("datapack") != null) {
                            JSONObject dp = obj.getJSONObject("datapack");
                            if (dp.optJSONArray("parts") != null && dp.optJSONArray("parts").length() > 0) return dp;
                        }
                        if (obj.optJSONArray("parts") != null && obj.optJSONArray("parts").length() > 0) return obj;
                    }
                } finally {
                    conn.disconnect();
                }
            } catch (Exception e) {
                lastErr = e;
            }
        }
        throw (lastErr != null ? lastErr : new IOException("无法读取清单"));
    }

    private HttpURLConnection openConn(String urlStr, long rangeStart) throws IOException {
        String cur = urlStr;
        for (int hop = 0; hop < 6; hop++) {
            HttpURLConnection conn = (HttpURLConnection) new URL(cur).openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(30000);
            conn.setRequestProperty("User-Agent", "DestinyChildInstaller/1.0");
            if (rangeStart > 0) conn.setRequestProperty("Range", "bytes=" + rangeStart + "-");
            int code = conn.getResponseCode();
            if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                String loc = conn.getHeaderField("Location");
                conn.disconnect();
                if (loc == null || loc.isEmpty()) throw new IOException("Empty redirect");
                cur = new URL(new URL(cur), loc).toString();
                continue;
            }
            return conn;
        }
        throw new IOException("Too many redirects");
    }

    private void downloadWithResume(
            String urlStr, File dst, long expectedSize, String expectedSha,
            int partNum, int partTotal, String fn, long doneBefore, long totalBytes) throws Exception {
        for (int attempt = 1; attempt <= 5; attempt++) {
            if (cancelled) return;
            try {
                long existing = dst.exists() ? dst.length() : 0L;
                if (expectedSize > 0 && existing > expectedSize) {
                    dst.delete();
                    existing = 0L;
                }
                if (expectedSize > 0 && existing == expectedSize) {
                    setUi(String.format(Locale.US, "正在校验分包 %d/%d (%s)...", partNum, partTotal, fn), "SHA-256 校验中", -1);
                    if (expectedSha.isEmpty() || verifySha256(dst, expectedSha)) return;
                    dst.delete();
                    existing = 0L;
                }
                HttpURLConnection conn = openConn(urlStr, existing);
                try {
                    int code = conn.getResponseCode();
                    if (code == 416) {
                        dst.delete();
                        existing = 0L;
                        continue;
                    }
                    if (code != 200 && code != 206) throw new IOException("HTTP " + code);
                    boolean append = (code == 206 && existing > 0);
                    if (!append) existing = 0L;
                    long totalForPart = expectedSize > 0 ? expectedSize : Math.max(1L, conn.getContentLengthLong() + existing);

                    try (InputStream is = new BufferedInputStream(conn.getInputStream(), 65536);
                         RandomAccessFile raf = new RandomAccessFile(dst, "rw")) {
                        if (append) raf.seek(existing); else raf.setLength(0);
                        byte[] buf = new byte[65536];
                        long cur = existing;
                        long lastTs = System.currentTimeMillis();
                        long lastB = cur;
                        int n;
                        while ((n = is.read(buf)) != -1) {
                            if (cancelled) return;
                            raf.write(buf, 0, n);
                            cur += n;
                            long now = System.currentTimeMillis();
                            if (now - lastTs >= 350) {
                                double mbps = ((cur - lastB) / 1048576.0) / Math.max(0.05, (now - lastTs) / 1000.0);
                                double pct = (cur * 100.0) / Math.max(1L, totalForPart);
                                int overall = (int) (((doneBefore + cur) * 1000L) / Math.max(1L, totalBytes));
                                setUi(
                                        String.format(Locale.US, "正在下载分包 %d/%d (%.1f%%)", partNum, partTotal, pct),
                                        String.format(Locale.US, "%s · %.1f / %.1f MB · %.1f MB/s",
                                                fn, cur / 1048576.0, totalForPart / 1048576.0, mbps),
                                        overall
                                );
                                lastTs = now;
                                lastB = cur;
                            }
                        }
                    }
                } finally {
                    conn.disconnect();
                }
                if (expectedSize > 0 && dst.length() != expectedSize) {
                    throw new IOException("下载字节不完整，准备断点续传");
                }
                if (!expectedSha.isEmpty()) {
                    setUi(String.format(Locale.US, "正在校验分包 %d/%d (%s)...", partNum, partTotal, fn), "SHA-256 校验中", -1);
                    if (!verifySha256(dst, expectedSha)) {
                        dst.delete();
                        throw new IOException("SHA-256 校验失败，将重新下载");
                    }
                }
                return;
            } catch (Exception e) {
                if (attempt >= 5) throw e;
                setUi(String.format(Locale.US, "网络波动，第 %d 次断点重连...", attempt + 1), String.valueOf(e.getMessage()), -1);
                try { Thread.sleep(1500L * attempt); } catch (InterruptedException ignored) {}
            }
        }
    }

    private boolean verifySha256(File f, String expectedHex) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] buf = new byte[131072];
        try (InputStream is = new BufferedInputStream(new FileInputStream(f), 131072)) {
            int n;
            while ((n = is.read(buf)) != -1) {
                if (cancelled) return false;
                md.update(buf, 0, n);
            }
        }
        StringBuilder sb = new StringBuilder(64);
        for (byte b : md.digest()) sb.append(String.format("%02x", b));
        return sb.toString().equalsIgnoreCase(expectedHex);
    }

    private int extractZip(File zipFile, File destRoot, int partNum, int partTotal, String fn) throws IOException {
        String rootCanon = destRoot.getCanonicalPath() + File.separator;
        byte[] buf = new byte[65536];
        int count = 0;
        long lastUi = 0;
        try (ZipInputStream zis = new ZipInputStream(new BufferedInputStream(new FileInputStream(zipFile), 131072))) {
            ZipEntry entry;
            while ((entry = zis.getNextEntry()) != null) {
                if (cancelled) return count;
                String name = entry.getName().replace('\\', '/');
                if (name.isEmpty() || name.startsWith("/") || name.contains("..")) {
                    zis.closeEntry();
                    continue;
                }
                File out = new File(destRoot, name);
                if (!out.getCanonicalPath().startsWith(rootCanon)) {
                    zis.closeEntry();
                    continue;
                }
                if (entry.isDirectory()) {
                    out.mkdirs();
                } else {
                    File parent = out.getParentFile();
                    if (parent != null && !parent.exists()) parent.mkdirs();
                    try (BufferedOutputStream bos = new BufferedOutputStream(new FileOutputStream(out), 65536)) {
                        int n;
                        while ((n = zis.read(buf)) != -1) bos.write(buf, 0, n);
                    }
                    count++;
                    long now = System.currentTimeMillis();
                    if (now - lastUi >= 400) {
                        final int c = count;
                        setUi(String.format(Locale.US, "正在解压分包 %d/%d (%s)...", partNum, partTotal, fn),
                                String.format(Locale.US, "已写入 %d 个资源文件...", c), -1);
                        lastUi = now;
                    }
                }
                zis.closeEntry();
            }
        }
        return count;
    }

    private JSONObject loadState(File dir) {
        try {
            File f = new File(dir, STATE_FILE);
            if (f.exists()) {
                try (FileInputStream fis = new FileInputStream(f); ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
                    byte[] b = new byte[4096];
                    int n;
                    while ((n = fis.read(b)) != -1) bos.write(b, 0, n);
                    return new JSONObject(bos.toString("UTF-8"));
                }
            }
        } catch (Exception ignored) {}
        return new JSONObject();
    }

    private void saveState(File dir, JSONObject st) {
        try {
            File tmp = new File(dir, STATE_FILE + ".tmp");
            File dst = new File(dir, STATE_FILE);
            try (FileOutputStream fos = new FileOutputStream(tmp)) {
                fos.write(st.toString(2).getBytes(StandardCharsets.UTF_8));
            }
            if (dst.exists()) dst.delete();
            tmp.renameTo(dst);
        } catch (Exception ignored) {}
    }
}
