package com.dcmod.installer;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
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
import android.provider.DocumentsContract;
import android.provider.Settings;
import android.system.Os;
import android.system.StructStat;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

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
import java.net.HttpURLConnection;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipInputStream;

public class InstallerActivity extends Activity {
    private static final String GAME_PKG = "com.NextFloor.DestinyChild";
    private static final String GAME_APK_URL = "https://res.example.com/destiny-child-2.9.5.apk";
    private static final String MANIFEST_PRIMARY = "https://dc.example.com/api/datapack/manifest";
    private static final String MANIFEST_FALLBACK = "https://res.example.com/manifest.json";
    private static final String DEFAULT_SERVER_ADDR = "http://direct.example.com/GameServer/";
    private static final String FALLBACK_SERVER_ADDR = "https://dc.example.com/GameServer/";
    private static final String DEFAULT_PATCH_HOST = "res.example.com";
    private static final String DEFAULT_R2_BASE = "https://res.example.com";
    private static final String STATE_FILE = ".dc_r2_installed.json";

    private static final int REQ_PERM = 1001;
    private static final int REQ_SAF_GAME_DIR = 1002;
    private static final int REQ_PICK_LOCAL_ZIP = 1003;
    private static final int REQ_NOTIF_PERM = 1004;

    private static final int MODE_CLOUD = 0;
    private static final int MODE_PAN = 1;
    private static final int MODE_LOCAL = 2;
    private static final int MODE_LAN = 3;

    private static final String PREFS = "dc_installer_v2";
    private static final String PREF_THREADS = "threads";
    private static final String PREF_CUSTOM_BASE = "custom_base";
    private static final String PREF_LOCAL_DIR = "local_dir";
    private static final String PREF_SAF_URI = "saf_tree_uri";
    private static final String PREF_SERVER_ADDR = "server_addr";

    private SharedPreferences prefs;
    private Handler ui;
    private WirelessAdbHelper adbHelper;

    private TextView envBadge;
    private TextView statusTv;
    private TextView detailTv;
    private TextView logTv;
    private ProgressBar progressBar;

    private Button btnPerm;
    private Button btnInstallGame;
    private LinearLayout cardStepAutoWrite;
    private TextView tvAutoWriteStatus;
    private Button btnPrimaryAction;
    private Button btnCancel;
    private Button btnLaunch;

    private final Button[] tabBtns = new Button[4];
    private LinearLayout panelCloud;
    private LinearLayout panelPan;
    private LinearLayout panelLocal;
    private LinearLayout panelLan;
    private LinearLayout panelMore;
    private Button btnToggleMore;
    private Button btnToggleLog;

    private Button btnSpeedNormal;
    private Button btnSpeedFast;

    private TextView tvPanHint;
    private EditText etLocalDir;
    private TextView tvLocalScanResult;
    private EditText etCustomBase;

    private Button btnSafGrant;
    private EditText etPairPort;
    private EditText etPairCode;
    private EditText etConnPort;
    private EditText etServerAddr;

    private int currentMode = MODE_CLOUD;
    private int dlThreads = 12;
    private Uri safTreeUri = null;
    private String panQuarkUrl = "";
    private String panBaiduUrl = "";
    private volatile boolean working = false;
    private volatile boolean cancelled = false;
    private final StringBuilder logBuf = new StringBuilder();

    private final BroadcastReceiver adbStateReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (intent == null) return;
            String msg = intent.getStringExtra(AdbPairReceiver.EXTRA_MSG);
            boolean ok = intent.getBooleanExtra(AdbPairReceiver.EXTRA_OK, false);
            if (msg != null && !msg.isEmpty()) {
                appendLog("[自动安装] " + msg);
                if (tvAutoWriteStatus != null) tvAutoWriteStatus.setText(msg);
                toast(msg);
            }
            if (ok) {
                WirelessAdbHelper.GameDataStatus st = adbHelper != null ? adbHelper.getLastDataStatus() : null;
                if (st != null && st.isCompleteAndReadable()) {
                    setUi("🎉 已自动修复游戏目录权限！", "检测到 " + st.fileCount + " 个游戏文件完整可读，无需重新解压，直接点绿色按钮启动游戏！", 1000);
                } else {
                    setUi("✅ 全自动安装已开启！", "现在直接点下方金色按钮，下载完会自动帮你装进游戏！", 1000);
                }
            }
            refreshState();
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        dlThreads = prefs.getInt(PREF_THREADS, 12);
        String savedSaf = prefs.getString(PREF_SAF_URI, "");
        if (!savedSaf.isEmpty()) {
            try { safTreeUri = Uri.parse(savedSaf); } catch (Exception ignored) {}
        }
        ui = new Handler(Looper.getMainLooper());
        try {
            adbHelper = WirelessAdbHelper.get(this);
        } catch (Throwable t) {
            appendLog("[WARN] 无线调试组件初始化异常: " + t.getMessage());
        }

        IntentFilter flt = new IntentFilter(AdbPairReceiver.ACTION_ADB_STATE_CHANGED);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(adbStateReceiver, flt, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(adbStateReceiver, flt);
        }

        buildUi();
        requestBasicPermsIfNeeded();
        refreshState();
        prefetchRemoteMetaAsync();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!working) refreshState();
    }

    @Override
    protected void onDestroy() {
        cancelled = true;
        try { unregisterReceiver(adbStateReceiver); } catch (Exception ignored) {}
        super.onDestroy();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_NOTIF_PERM) {
            launchWirelessPairingWizard();
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        if (requestCode == REQ_SAF_GAME_DIR) {
            try {
                final int flags = data.getFlags()
                        & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                getContentResolver().takePersistableUriPermission(uri, flags);
                safTreeUri = uri;
                prefs.edit().putString(PREF_SAF_URI, uri.toString()).apply();
                toast("✅ 授权成功！现在可以自动装进游戏了");
            } catch (Exception e) {
                toast("授权未成功：" + e.getMessage());
            }
            refreshState();
        } else if (requestCode == REQ_PICK_LOCAL_ZIP) {
            startImportPickedZipUri(uri);
        }
    }

    private void buildUi() {
        float dp = getResources().getDisplayMetrics().density;
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(Color.parseColor("#0B0E17"));
        sv.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        int pad = (int) (14 * dp);
        root.setPadding(pad, (int) (24 * dp), pad, (int) (24 * dp));

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int cpad = (int) (16 * dp);
        card.setPadding(cpad, cpad, cpad, cpad);
        card.setBackground(roundRect("#151A28", "#4A3D24", 14 * dp, Math.max(1, (int) (1.5f * dp))));

        // Title
        TextView title = new TextView(this);
        title.setText("天命之子 · 一键安装器");
        title.setTextColor(Color.parseColor("#F5C451"));
        title.setTextSize(20.5f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.CENTER);
        card.addView(title);

        TextView sub = new TextView(this);
        sub.setText("照着下面 1 → 2 → 3 点完就能直接玩（装完可卸载本安装器）");
        sub.setTextColor(Color.parseColor("#9AA7C0"));
        sub.setTextSize(12f);
        sub.setGravity(Gravity.CENTER);
        card.addView(sub, marginLp(dp, 4, 12));

        // Clean 3-line status checklist
        envBadge = new TextView(this);
        envBadge.setTextColor(Color.parseColor("#E2EAF8"));
        envBadge.setTextSize(13f);
        envBadge.setLineSpacing(4 * dp, 1.0f);
        envBadge.setPadding((int) (13 * dp), (int) (11 * dp), (int) (13 * dp), (int) (11 * dp));
        envBadge.setBackground(roundRect("#0F1320", "#2A334A", 10 * dp, 1));
        card.addView(envBadge, marginLp(dp, 0, 12));

        // Optional File Permission button (only shown when needed)
        btnPerm = makeBtn("先点这里：允许访问手机文件", "#37486B", "#FFFFFF", dp);
        btnPerm.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openAllFilesPermission(); }
        });
        card.addView(btnPerm, marginLp(dp, 0, 8));

        // STEP 1: Install embedded game APK
        btnInstallGame = makeBtn("第 1 步：点我安装《天命之子》游戏本体（免下载）", "#3B65B8", "#FFFFFF", dp);
        btnInstallGame.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!working) startInstallGameApk(); }
        });
        card.addView(btnInstallGame, marginLp(dp, 0, 10));

        // STEP 2 (Optional, auto-hidden on devices that already support direct write): Foolproof Wireless Auto-Install Card
        cardStepAutoWrite = makeSubPanel(dp);
        cardStepAutoWrite.setBackground(roundRect("#121A2D", "#4A5E8A", 11 * dp, Math.max(1, (int) (1.2f * dp))));

        TextView step2Title = new TextView(this);
        step2Title.setText("第 2 步（可选）：开启自动装进游戏，免手动解压");
        step2Title.setTextColor(Color.parseColor("#F5C451"));
        step2Title.setTextSize(13.5f);
        step2Title.setTypeface(Typeface.DEFAULT_BOLD);
        cardStepAutoWrite.addView(step2Title);

        tvAutoWriteStatus = new TextView(this);
        tvAutoWriteStatus.setText("点下方蓝色按钮后，只需 3 秒小步骤：\n"
                + "① 打开「无线调试」开关 → 点「使用配对码配对设备」\n"
                + "② 看到屏幕上的 6 位数字 → 下拉手机顶部通知栏填入这 6 位数字\n"
                + "③ 提示成功后回到本页面，以后下载完自动帮你装好！");
        tvAutoWriteStatus.setTextColor(Color.parseColor("#CED9EE"));
        tvAutoWriteStatus.setTextSize(12f);
        tvAutoWriteStatus.setLineSpacing(3 * dp, 1.0f);
        cardStepAutoWrite.addView(tvAutoWriteStatus, marginLp(dp, 6, 8));

        Button btnPairWizard = makeBtn("⚡ 点我开启自动安装（填一次 6 位数字）", "#2B62B0", "#FFFFFF", dp);
        btnPairWizard.setTextSize(13f);
        btnPairWizard.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { requestNotifAndStartPairingWizard(); }
        });
        cardStepAutoWrite.addView(btnPairWizard, marginLp(dp, 0, 6));

        Button btnAutoConnAdb = makeBtn("🔌 之前填过数字？点这里一键重连", "#246B53", "#FFFFFF", dp);
        btnAutoConnAdb.setTextSize(12.5f);
        btnAutoConnAdb.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { startManualOrAutoConnectAdb(); }
        });
        cardStepAutoWrite.addView(btnAutoConnAdb, marginLp(dp, 0, 2));
        card.addView(cardStepAutoWrite, marginLp(dp, 0, 12));

        // STEP 3: Choose How to Get Game Data
        TextView sec3 = new TextView(this);
        sec3.setText("最后一步：选一种方式装入游戏数据（约 9.1 GB）");
        sec3.setTextColor(Color.parseColor("#ECF1FC"));
        sec3.setTextSize(13.8f);
        sec3.setTypeface(Typeface.DEFAULT_BOLD);
        card.addView(sec3, marginLp(dp, 2, 8));

        String[] tabLabels = new String[]{
                "🚀 直接高速下载",
                "☁️ 夸克/百度网盘",
                "📂 我已下好压缩包",
                "📡 电脑局域网传"
        };
        for (int row = 0; row < 2; row++) {
            LinearLayout tabRow = new LinearLayout(this);
            tabRow.setOrientation(LinearLayout.HORIZONTAL);
            for (int col = 0; col < 2; col++) {
                final int modeIdx = row * 2 + col;
                Button tb = new Button(this);
                tb.setText(tabLabels[modeIdx]);
                tb.setTextSize(12.8f);
                tb.setTypeface(Typeface.DEFAULT_BOLD);
                tb.setAllCaps(false);
                tb.setPadding((int) (6 * dp), (int) (8 * dp), (int) (6 * dp), (int) (8 * dp));
                tb.setMinimumHeight((int) (42 * dp));
                tb.setOnClickListener(new View.OnClickListener() {
                    @Override public void onClick(View v) { selectMode(modeIdx); }
                });
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
                if (col == 0) lp.rightMargin = (int) (6 * dp);
                tabRow.addView(tb, lp);
                tabBtns[modeIdx] = tb;
            }
            card.addView(tabRow, marginLp(dp, 0, 6));
        }

        // Mode 0: Direct Fast Download (Simple 2-option speed toggle!)
        panelCloud = makeSubPanel(dp);
        TextView tvCloudTip = new TextView(this);
        tvCloudTip.setText("直接点下面金色按钮即可自动下载，断网或切后台会自动记住进度，下次接着下。建议连 Wi-Fi！");
        tvCloudTip.setTextColor(Color.parseColor("#C7D3EA"));
        tvCloudTip.setTextSize(12.2f);
        tvCloudTip.setLineSpacing(2 * dp, 1.0f);
        panelCloud.addView(tvCloudTip);

        LinearLayout spRow = new LinearLayout(this);
        spRow.setOrientation(LinearLayout.HORIZONTAL);
        btnSpeedFast = makeBtn("⚡ 极速模式（推荐）", "#F5C451", "#181208", dp);
        btnSpeedFast.setTextSize(12.5f);
        btnSpeedFast.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { setSpeedPreset(12); }
        });
        btnSpeedNormal = makeBtn("📶 稳定模式（弱网用）", "#1A2236", "#C4D0E8", dp);
        btnSpeedNormal.setTextSize(12.5f);
        btnSpeedNormal.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { setSpeedPreset(6); }
        });
        LinearLayout.LayoutParams lpS1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        lpS1.rightMargin = (int) (6 * dp);
        spRow.addView(btnSpeedFast, lpS1);
        spRow.addView(btnSpeedNormal, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f));
        panelCloud.addView(spRow, marginLp(dp, 8, 2));
        card.addView(panelCloud, marginLp(dp, 2, 10));

        // Mode 1: Quark / Baidu Pan
        panelPan = makeSubPanel(dp);
        tvPanHint = new TextView(this);
        tvPanHint.setText("国内最快的办法：\n① 点下方按钮去网盘下载「完整资源包.zip」到手机\n② 下完回到这里，点下面金色按钮自动找到并装进游戏！");
        tvPanHint.setTextColor(Color.parseColor("#C7D3EA"));
        tvPanHint.setTextSize(12.2f);
        tvPanHint.setLineSpacing(2.5f * dp, 1.0f);
        panelPan.addView(tvPanHint);

        LinearLayout panRow = new LinearLayout(this);
        panRow.setOrientation(LinearLayout.HORIZONTAL);
        Button btnQ = makeBtn("去夸克网盘下载", "#2F66D0", "#FFFFFF", dp);
        btnQ.setTextSize(12.5f);
        btnQ.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openExternalPan(panQuarkUrl, "夸克网盘"); }
        });
        Button btnB = makeBtn("去百度网盘下载", "#2579C7", "#FFFFFF", dp);
        btnB.setTextSize(12.5f);
        btnB.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openExternalPan(panBaiduUrl, "百度网盘"); }
        });
        LinearLayout.LayoutParams lpP1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        lpP1.rightMargin = (int) (6 * dp);
        panRow.addView(btnQ, lpP1);
        panRow.addView(btnB, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f));
        panelPan.addView(panRow, marginLp(dp, 8, 6));

        Button btnPickPan = makeBtn("我下好了，点这里手动选压缩包直接装", "#324160", "#EEF2FF", dp);
        btnPickPan.setTextSize(12.5f);
        btnPickPan.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!working) pickLocalZipFile(); }
        });
        panelPan.addView(btnPickPan, marginLp(dp, 0, 2));
        card.addView(panelPan, marginLp(dp, 2, 10));

        // Mode 2: Local ZIP Import
        panelLocal = makeSubPanel(dp);
        TextView tvLocalDesc = new TextView(this);
        tvLocalDesc.setText("会自动在手机下载目录、夸克、百度网盘文件夹里帮你找下好的游戏压缩包，直接点金色按钮就能装！");
        tvLocalDesc.setTextColor(Color.parseColor("#C7D3EA"));
        tvLocalDesc.setTextSize(12.2f);
        panelLocal.addView(tvLocalDesc);

        etLocalDir = makeEditText(dp,
                prefs.getString(PREF_LOCAL_DIR, getFallbackDownloadDir().getAbsolutePath()),
                "也可以粘贴你的文件夹路径");
        panelLocal.addView(etLocalDir, marginLp(dp, 8, 6));

        LinearLayout locRow = new LinearLayout(this);
        locRow.setOrientation(LinearLayout.HORIZONTAL);
        Button btnScanNow = makeBtn("重新查找压缩包", "#354463", "#EEF2FF", dp);
        btnScanNow.setTextSize(12.5f);
        btnScanNow.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { scanLocalSourcesUi(); }
        });
        Button btnPickZip = makeBtn("直接挑选文件", "#354463", "#EEF2FF", dp);
        btnPickZip.setTextSize(12.5f);
        btnPickZip.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!working) pickLocalZipFile(); }
        });
        LinearLayout.LayoutParams lpL1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        lpL1.rightMargin = (int) (6 * dp);
        locRow.addView(btnScanNow, lpL1);
        locRow.addView(btnPickZip, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f));
        panelLocal.addView(locRow, marginLp(dp, 0, 6));

        tvLocalScanResult = new TextView(this);
        tvLocalScanResult.setText("正在准备查找本地压缩包...");
        tvLocalScanResult.setTextColor(Color.parseColor("#98A7C2"));
        tvLocalScanResult.setTextSize(11.8f);
        panelLocal.addView(tvLocalScanResult);
        card.addView(panelLocal, marginLp(dp, 2, 10));

        // Mode 3: LAN / Custom URL
        panelLan = makeSubPanel(dp);
        TextView tvLanDesc = new TextView(this);
        tvLanDesc.setText("家里手机和电脑连同一个 Wi-Fi 时：在电脑上双击「启动局域网高速资源站.bat」，把窗口里显示的绿色网址填下面，2 分钟满速装完！");
        tvLanDesc.setTextColor(Color.parseColor("#C7D3EA"));
        tvLanDesc.setTextSize(12.2f);
        panelLan.addView(tvLanDesc);

        etCustomBase = makeEditText(dp, prefs.getString(PREF_CUSTOM_BASE, ""), "填入网址，例如 http://192.168.1.100:8899");
        etCustomBase.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        panelLan.addView(etCustomBase, marginLp(dp, 8, 2));
        card.addView(panelLan, marginLp(dp, 2, 10));

        // Progress Bar + Big Readable Status
        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setMax(1000);
        progressBar.setProgress(0);
        card.addView(progressBar, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, (int) (13 * dp)));

        statusTv = new TextView(this);
        statusTv.setText("准备就绪，按上面步骤点按钮即可");
        statusTv.setTextColor(Color.parseColor("#F1F5FF"));
        statusTv.setTextSize(14f);
        statusTv.setTypeface(Typeface.DEFAULT_BOLD);
        statusTv.setGravity(Gravity.CENTER);
        card.addView(statusTv, marginLp(dp, 6, 2));

        detailTv = new TextView(this);
        detailTv.setText("");
        detailTv.setTextColor(Color.parseColor("#92A1BC"));
        detailTv.setTextSize(12f);
        detailTv.setGravity(Gravity.CENTER);
        card.addView(detailTv, marginLp(dp, 0, 10));

        // Big Gold Primary Action Button
        btnPrimaryAction = makeBtn("🚀 开始自动高速下载并安装", "#F5C451", "#181208", dp);
        btnPrimaryAction.setTextSize(15f);
        btnPrimaryAction.setMinimumHeight((int) (50 * dp));
        btnPrimaryAction.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!working) handlePrimaryAction(); }
        });
        card.addView(btnPrimaryAction, marginLp(dp, 0, 8));

        btnCancel = makeBtn("⏸ 暂停下载（进度会自动保留）", "#6E2E36", "#FFE8EC", dp);
        btnCancel.setVisibility(View.GONE);
        btnCancel.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                cancelled = true;
                toast("正在暂停，已下载的进度不会丢失");
            }
        });
        card.addView(btnCancel, marginLp(dp, 0, 8));

        // Big Green Launch Game Button
        btnLaunch = makeBtn("🎮 启动《天命之子》", "#26965D", "#FFFFFF", dp);
        btnLaunch.setTextSize(15f);
        btnLaunch.setMinimumHeight((int) (48 * dp));
        btnLaunch.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { launchGame(); }
        });
        card.addView(btnLaunch, marginLp(dp, 0, 10));

        // Collapsible "More Tools" (keeps manual pairing fallback, SAF, MT/ZA, logs neatly tucked away!)
        LinearLayout footRow = new LinearLayout(this);
        footRow.setOrientation(LinearLayout.HORIZONTAL);
        btnToggleMore = makeBtn("更多工具 / 手动配对 ▾", "#1A2030", "#95A4C0", dp);
        btnToggleMore.setTextSize(11.8f);
        btnToggleMore.setMinimumHeight((int) (36 * dp));
        btnToggleMore.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                boolean show = panelMore.getVisibility() != View.VISIBLE;
                panelMore.setVisibility(show ? View.VISIBLE : View.GONE);
                btnToggleMore.setText(show ? "收起更多工具 ▴" : "更多工具 / 手动配对 ▾");
            }
        });
        btnToggleLog = makeBtn("查看详细日志 ▾", "#1A2030", "#95A4C0", dp);
        btnToggleLog.setTextSize(11.8f);
        btnToggleLog.setMinimumHeight((int) (36 * dp));
        btnToggleLog.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                boolean show = logTv.getVisibility() != View.VISIBLE;
                logTv.setVisibility(show ? View.VISIBLE : View.GONE);
                btnToggleLog.setText(show ? "隐藏详细日志 ▴" : "查看详细日志 ▾");
            }
        });
        LinearLayout.LayoutParams lpF1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.2f);
        lpF1.rightMargin = (int) (6 * dp);
        footRow.addView(btnToggleMore, lpF1);
        footRow.addView(btnToggleLog, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f));
        card.addView(footRow, marginLp(dp, 2, 6));

        // Collapsible More Tools Panel
        panelMore = makeSubPanel(dp);
        panelMore.setVisibility(View.GONE);

        // Server Switch / Custom Server Section (0.1s config.txt write, zero permission scan!)
        TextView tvSrvTip = new TextView(this);
        tvSrvTip.setText("🌐 服务器切换 / 自定义服务器（0.1 秒生效，免重装）：");
        tvSrvTip.setTextColor(Color.parseColor("#B6D4F5"));
        tvSrvTip.setTextSize(12f);
        tvSrvTip.setTypeface(Typeface.DEFAULT_BOLD);
        panelMore.addView(tvSrvTip, marginLp(dp, 0, 5));

        LinearLayout srvRow = new LinearLayout(this);
        srvRow.setOrientation(LinearLayout.HORIZONTAL);
        etServerAddr = makeEditText(dp, getActiveServerAddr(), "http://你的服务器/GameServer/");
        etServerAddr.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        Button btnApplySrv = makeBtn("秒切", "#1E6B52", "#FFFFFF", dp);
        btnApplySrv.setTextSize(12f);
        btnApplySrv.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                String norm = normalizeServerAddr(etServerAddr.getText().toString());
                etServerAddr.setText(norm);
                prefs.edit().putString(PREF_SERVER_ADDR, norm).apply();
                switchServerOnlyAction(norm);
            }
        });
        LinearLayout.LayoutParams lpSrvEt = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 2.2f);
        lpSrvEt.rightMargin = (int) (5 * dp);
        srvRow.addView(etServerAddr, lpSrvEt);
        srvRow.addView(btnApplySrv, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.75f));
        panelMore.addView(srvRow, marginLp(dp, 0, 5));

        LinearLayout srvPresetRow = new LinearLayout(this);
        srvPresetRow.setOrientation(LinearLayout.HORIZONTAL);
        Button btnPresetDirect = makeBtn("⚡ 切默认直连服", "#1E4B6E", "#E6F4FF", dp);
        btnPresetDirect.setTextSize(11.5f);
        btnPresetDirect.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                etServerAddr.setText(DEFAULT_SERVER_ADDR);
                prefs.edit().putString(PREF_SERVER_ADDR, DEFAULT_SERVER_ADDR).apply();
                switchServerOnlyAction(DEFAULT_SERVER_ADDR);
            }
        });
        Button btnPresetFallback = makeBtn("🛡️ 切备用 HTTPS", "#2A3348", "#D7E3F8", dp);
        btnPresetFallback.setTextSize(11.5f);
        btnPresetFallback.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                etServerAddr.setText(FALLBACK_SERVER_ADDR);
                prefs.edit().putString(PREF_SERVER_ADDR, FALLBACK_SERVER_ADDR).apply();
                switchServerOnlyAction(FALLBACK_SERVER_ADDR);
            }
        });
        LinearLayout.LayoutParams lpSrvP1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        lpSrvP1.rightMargin = (int) (5 * dp);
        srvPresetRow.addView(btnPresetDirect, lpSrvP1);
        srvPresetRow.addView(btnPresetFallback, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f));
        panelMore.addView(srvPresetRow, marginLp(dp, 0, 10));

        TextView tvManTip = new TextView(this);
        tvManTip.setText("如果手机没弹出通知栏输入框，可以把「无线调试」弹窗里的 5 位端口和 6 位配对码直接填这里：");
        tvManTip.setTextColor(Color.parseColor("#9BA9C4"));
        tvManTip.setTextSize(11.5f);
        panelMore.addView(tvManTip, marginLp(dp, 0, 6));

        LinearLayout pairRow = new LinearLayout(this);
        pairRow.setOrientation(LinearLayout.HORIZONTAL);
        etPairPort = makeEditText(dp, "", "5位端口");
        etPairPort.setInputType(InputType.TYPE_CLASS_NUMBER);
        etPairCode = makeEditText(dp, "", "6位配对码");
        etPairCode.setInputType(InputType.TYPE_CLASS_NUMBER);
        Button btnDoPair = makeBtn("配对", "#34528A", "#FFFFFF", dp);
        btnDoPair.setTextSize(12f);
        btnDoPair.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { startManualPairAdb(); }
        });
        LinearLayout.LayoutParams lpPP = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        lpPP.rightMargin = (int) (5 * dp);
        LinearLayout.LayoutParams lpPC = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.1f);
        lpPC.rightMargin = (int) (5 * dp);
        pairRow.addView(etPairPort, lpPP);
        pairRow.addView(etPairCode, lpPC);
        pairRow.addView(btnDoPair, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.8f));
        panelMore.addView(pairRow, marginLp(dp, 0, 6));

        LinearLayout connRow = new LinearLayout(this);
        connRow.setOrientation(LinearLayout.HORIZONTAL);
        etConnPort = makeEditText(dp, "", "无线调试主端口（留空自动找）");
        etConnPort.setInputType(InputType.TYPE_CLASS_NUMBER);
        Button btnDoConn = makeBtn("连接", "#2A6B52", "#FFFFFF", dp);
        btnDoConn.setTextSize(12f);
        btnDoConn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { startManualOrAutoConnectAdb(); }
        });
        LinearLayout.LayoutParams lpCP = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.8f);
        lpCP.rightMargin = (int) (5 * dp);
        connRow.addView(etConnPort, lpCP);
        connRow.addView(btnDoConn, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.8f));
        panelMore.addView(connRow, marginLp(dp, 0, 8));

        btnSafGrant = makeBtn("🔓 旧版安卓(11~13)免配对一键授权文件夹", "#2D4C7C", "#FFFFFF", dp);
        btnSafGrant.setTextSize(12f);
        btnSafGrant.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { requestSafGameDir(); }
        });
        panelMore.addView(btnSafGrant, marginLp(dp, 0, 6));

        LinearLayout extRow = new LinearLayout(this);
        extRow.setOrientation(LinearLayout.HORIZONTAL);
        Button btnCopyCmd = makeBtn("复制电脑/终端命令", "#2A3348", "#D7E3F8", dp);
        btnCopyCmd.setTextSize(11.5f);
        btnCopyCmd.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { copyAdbExtractCommand(); }
        });
        Button btnMt = makeBtn("打开解压软件", "#2A3348", "#D7E3F8", dp);
        btnMt.setTextSize(11.5f);
        btnMt.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openFileManagerHelper(); }
        });
        Button btnCfg = makeBtn("修复目录权限", "#2A3348", "#D7E3F8", dp);
        btnCfg.setTextSize(11.5f);
        btnCfg.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { writeConfigTxtAction(); }
        });
        LinearLayout.LayoutParams lpE1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.1f);
        lpE1.rightMargin = (int) (5 * dp);
        LinearLayout.LayoutParams lpE2 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        lpE2.rightMargin = (int) (5 * dp);
        extRow.addView(btnCopyCmd, lpE1);
        extRow.addView(btnMt, lpE2);
        extRow.addView(btnCfg, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f));
        panelMore.addView(extRow, marginLp(dp, 0, 2));
        card.addView(panelMore, marginLp(dp, 0, 6));

        // Collapsible Log View (hidden by default for super clean UI!)
        logTv = new TextView(this);
        logTv.setVisibility(View.GONE);
        logTv.setTextColor(Color.parseColor("#7D8BA5"));
        logTv.setTextSize(10.8f);
        logTv.setTypeface(Typeface.MONOSPACE);
        logTv.setPadding((int) (10 * dp), (int) (8 * dp), (int) (10 * dp), (int) (8 * dp));
        logTv.setBackground(roundRect("#0A0D15", "#1C2438", 8 * dp, 1));
        logTv.setText("[Ready] 安装器 v2.2.4 已就绪（工具内支持自定义服务器秒切 + 权限自愈）\n");
        card.addView(logTv, marginLp(dp, 2, 0));

        root.addView(card, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        sv.addView(root);
        setContentView(sv);

        setSpeedPreset(dlThreads >= 10 ? 12 : 6);
        selectMode(MODE_CLOUD);
    }

    private void setSpeedPreset(int threads) {
        dlThreads = threads;
        prefs.edit().putInt(PREF_THREADS, dlThreads).apply();
        float dp = getResources().getDisplayMetrics().density;
        boolean fast = (dlThreads >= 10);
        btnSpeedFast.setBackground(roundRect(fast ? "#F5C451" : "#182033", fast ? "#F5C451" : "#303D5A", 8 * dp, 1));
        btnSpeedFast.setTextColor(Color.parseColor(fast ? "#181208" : "#C4D0E8"));
        btnSpeedNormal.setBackground(roundRect(!fast ? "#F5C451" : "#182033", !fast ? "#F5C451" : "#303D5A", 8 * dp, 1));
        btnSpeedNormal.setTextColor(Color.parseColor(!fast ? "#181208" : "#C4D0E8"));
    }

    // --- Built-in Wireless Debugging Pairing & Connection Flow ---

    private void requestNotifAndStartPairingWizard() {
        if (adbHelper == null) {
            toast("当前设备不支持内置无线调试，请用电脑一键脚本或解压软件");
            return;
        }
        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIF_PERM);
                return;
            }
        }
        launchWirelessPairingWizard();
    }

    private void launchWirelessPairingWizard() {
        if (adbHelper == null) return;
        appendLog("[自动安装] 启动无线调试配对监听并发送通知栏...");
        tvAutoWriteStatus.setText("⏳ 正在等待你输入 6 位配对码：\n"
                + "① 在刚打开的系统界面找到并开启「无线调试」\n"
                + "② 点「使用配对码配对设备」\n"
                + "③ 下拉顶部通知栏 → 点「输入 6 位配对码」填进去即可！");
        AdbPairReceiver.showPairingNotification(
                this,
                "天命之子：点我输入 6 位数字开启自动安装",
                "先在系统里打开「无线调试」→ 点「使用配对码配对设备」，看到 6 位数字后点下方按钮填进去！",
                true
        );

        adbHelper.startMdnsDiscovery(new WirelessAdbHelper.MdnsCallback() {
            @Override
            public void onPairingPort(final String host, final int port) {
                ui.post(new Runnable() {
                    @Override public void run() {
                        etPairPort.setText(String.valueOf(port));
                        tvAutoWriteStatus.setText("✅ 已自动找到配对端口（" + port + "）！现在下拉手机通知栏输入 6 位数字就完成了！");
                        appendLog("[mDNS] 发现配对端口: " + host + ":" + port);
                    }
                });
                AdbPairReceiver.showPairingNotification(
                        InstallerActivity.this,
                        "✅ 已找到配对窗口！点下方填入 6 位数字",
                        "点「输入 6 位配对码」填入屏幕上的 6 位数字，填完即可自动安装游戏！",
                        true
                );
            }

            @Override
            public void onConnectPort(final String host, final int port) {
                ui.post(new Runnable() {
                    @Override public void run() {
                        etConnPort.setText(String.valueOf(port));
                        appendLog("[mDNS] 发现连接端口: " + host + ":" + port);
                    }
                });
            }
        });

        try {
            startActivity(new Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS));
            toast("已发送顶部通知！请打开「无线调试」→「使用配对码配对设备」，再下拉通知栏填 6 位数字");
        } catch (Exception e) {
            try {
                startActivity(new Intent(Settings.ACTION_DEVICE_INFO_SETTINGS));
                toast("请先连续点击「版本号」7 次开启开发者选项，再进入「无线调试」");
            } catch (Exception ignored) {
                toast("请前往系统设置打开「开发者选项 → 无线调试」");
            }
        }
    }

    private void startManualPairAdb() {
        if (adbHelper == null) return;
        final String portStr = etPairPort.getText().toString().trim();
        final String codeStr = etPairCode.getText().toString().trim();
        if (portStr.isEmpty() || codeStr.isEmpty()) {
            toast("请填入弹窗里的 5 位端口和 6 位数字");
            return;
        }
        final int port;
        try { port = Integer.parseInt(portStr); } catch (Exception e) { toast("端口必须是数字"); return; }
        tvAutoWriteStatus.setText("⏳ 正在配对，请稍候 2 秒...");
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    boolean paired = adbHelper.pair("127.0.0.1", port, codeStr);
                    if (!paired) throw new IOException("配对码不对或已过期，请重新打开弹窗查看");
                    try { Thread.sleep(700); } catch (InterruptedException ignored) {}
                    int cPort = -1;
                    try {
                        String cs = etConnPort.getText().toString().trim();
                        if (!cs.isEmpty()) cPort = Integer.parseInt(cs);
                    } catch (Exception ignored) {}
                    boolean ok = adbHelper.connectAndVerify("127.0.0.1", cPort, GAME_PKG);
                    WirelessAdbHelper.GameDataStatus st = ok ? adbHelper.getLastDataStatus() : null;
                    if (ok && st != null && st.isCompleteAndReadable()) {
                        try { adbHelper.writeConfigTxt(GAME_PKG, DEFAULT_SERVER_ADDR, DEFAULT_PATCH_HOST); } catch (Exception ignored) {}
                    }
                    final String msg = !ok
                            ? "✅ 配对成功！请再点一下绿色「一键重连」按钮即可开始自动安装"
                            : (st != null && st.isCompleteAndReadable()
                                ? "🎉 连接成功并已自动修复游戏权限（" + st.fileCount + " 个文件完整可读）！直接点绿色按钮启动游戏！"
                                : "✅ 配对并连接成功！现在直接点下方金色按钮就会全自动装好游戏！");
                    ui.post(new Runnable() {
                        @Override public void run() {
                            tvAutoWriteStatus.setText(msg);
                            if (ok && st != null && st.isCompleteAndReadable()) {
                                setUi("🎉 已自动修复游戏目录权限！", "无需重新解压，直接点下方绿色「启动《天命之子》」开玩！", 1000);
                            }
                            toast(msg);
                            refreshState();
                        }
                    });
                } catch (final Exception e) {
                    appendLog("[ERR] " + e.getMessage());
                    ui.post(new Runnable() {
                        @Override public void run() {
                            tvAutoWriteStatus.setText("❌ 配对未成功：" + e.getMessage());
                            toast("配对未成功：" + e.getMessage());
                        }
                    });
                }
            }
        }, "dc-adb-pair-manual").start();
    }

    private void startManualOrAutoConnectAdb() {
        if (adbHelper == null) return;
        int cPort = -1;
        try {
            String cs = etConnPort.getText().toString().trim();
            if (!cs.isEmpty()) cPort = Integer.parseInt(cs);
        } catch (Exception ignored) {}
        final int targetPort = cPort;
        tvAutoWriteStatus.setText("⏳ 正在自动连接无线调试...");
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    boolean ok = adbHelper.connectAndVerify("127.0.0.1", targetPort, GAME_PKG);
                    final WirelessAdbHelper.GameDataStatus st = ok ? adbHelper.getLastDataStatus() : null;
                    if (ok && st != null && st.isCompleteAndReadable()) {
                        try { adbHelper.writeConfigTxt(GAME_PKG, DEFAULT_SERVER_ADDR, DEFAULT_PATCH_HOST); } catch (Exception ignored) {}
                    }
                    final String msg = !ok
                            ? "❌ 没连上：请先确认手机「无线调试」开关已打开，或先点蓝色按钮配对一次"
                            : (st != null && st.isCompleteAndReadable()
                                ? "🎉 连接成功并已自动修复权限（" + st.fileCount + " 个文件可读）！直接点绿色按钮启动游戏！"
                                : "✅ 连接成功！现在点金色按钮，下载完会自动帮你装进游戏！");
                    appendLog("[自动安装] " + msg + (st != null ? " [" + st.summary + "]" : ""));
                    ui.post(new Runnable() {
                        @Override public void run() {
                            tvAutoWriteStatus.setText(msg);
                            if (ok && st != null && st.isCompleteAndReadable()) {
                                setUi("🎉 已自动修复游戏目录权限！", "检测到完整资源并已修好权限，直接点绿色按钮启动游戏！", 1000);
                            }
                            toast(msg);
                            refreshState();
                        }
                    });
                } catch (final Exception e) {
                    appendLog("[ERR] " + e.getMessage());
                    ui.post(new Runnable() {
                        @Override public void run() {
                            tvAutoWriteStatus.setText("❌ 没连上：" + e.getMessage());
                            toast("没连上，请先确认已开启「无线调试」");
                        }
                    });
                }
            }
        }, "dc-adb-connect").start();
    }

    // --- UI Helpers ---

    private LinearLayout makeSubPanel(float dp) {
        LinearLayout ll = new LinearLayout(this);
        ll.setOrientation(LinearLayout.VERTICAL);
        int p = (int) (12 * dp);
        ll.setPadding(p, p, p, p);
        ll.setBackground(roundRect("#101522", "#263047", 10 * dp, 1));
        return ll;
    }

    private EditText makeEditText(float dp, String initial, String hint) {
        EditText et = new EditText(this);
        et.setText(initial);
        et.setHint(hint);
        et.setTextColor(Color.parseColor("#EEF3FF"));
        et.setHintTextColor(Color.parseColor("#6D7B96"));
        et.setTextSize(12.2f);
        et.setSingleLine(true);
        et.setPadding((int) (10 * dp), (int) (8 * dp), (int) (10 * dp), (int) (8 * dp));
        et.setBackground(roundRect("#0A0E17", "#344260", 8 * dp, 1));
        return et;
    }

    private GradientDrawable roundRect(String fillHex, String strokeHex, float radiusPx, int strokePx) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(Color.parseColor(fillHex));
        d.setCornerRadius(radiusPx);
        if (strokeHex != null && strokePx > 0) d.setStroke(strokePx, Color.parseColor(strokeHex));
        return d;
    }

    private Button makeBtn(String label, String bgHex, String fgHex, float dp) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextColor(Color.parseColor(fgHex));
        b.setTextSize(13.5f);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setAllCaps(false);
        b.setMinimumHeight((int) (42 * dp));
        b.setPadding((int) (10 * dp), (int) (8 * dp), (int) (10 * dp), (int) (8 * dp));
        b.setBackground(roundRect(bgHex, null, 9 * dp, 0));
        return b;
    }

    private LinearLayout.LayoutParams marginLp(float dp, int topDp, int bottomDp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = (int) (topDp * dp);
        lp.bottomMargin = (int) (bottomDp * dp);
        return lp;
    }

    private void selectMode(int mode) {
        currentMode = mode;
        float dp = getResources().getDisplayMetrics().density;
        for (int i = 0; i < 4; i++) {
            boolean active = (i == mode);
            tabBtns[i].setBackground(roundRect(
                    active ? "#2C3A5C" : "#121726",
                    active ? "#F5C451" : "#273047",
                    8 * dp,
                    active ? Math.max(2, (int) (1.5f * dp)) : 1
            ));
            tabBtns[i].setTextColor(Color.parseColor(active ? "#F7D06B" : "#9AA7C0"));
        }
        panelCloud.setVisibility(mode == MODE_CLOUD ? View.VISIBLE : View.GONE);
        panelPan.setVisibility(mode == MODE_PAN ? View.VISIBLE : View.GONE);
        panelLocal.setVisibility(mode == MODE_LOCAL ? View.VISIBLE : View.GONE);
        panelLan.setVisibility(mode == MODE_LAN ? View.VISIBLE : View.GONE);
        if (mode == MODE_LOCAL) scanLocalSourcesUi();
        updatePrimaryActionLabel();
    }

    private void updatePrimaryActionLabel() {
        if (currentMode == MODE_CLOUD) {
            btnPrimaryAction.setText("🚀 开始自动下载并安装游戏数据");
        } else if (currentMode == MODE_PAN) {
            btnPrimaryAction.setText("☁️ 我已从网盘下完，自动扫描安装");
        } else if (currentMode == MODE_LOCAL) {
            btnPrimaryAction.setText("📂 自动找到本地压缩包并安装");
        } else {
            btnPrimaryAction.setText("📡 从电脑局域网高速拉取安装");
        }
    }

    private void prefetchRemoteMetaAsync() {
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    JSONObject m = fetchManifest(null);
                    JSONObject pan = m.optJSONObject("pan_links");
                    if (pan != null) {
                        panQuarkUrl = pan.optString("quark", "").trim();
                        panBaiduUrl = pan.optString("baidu", "").trim();
                    }
                    ui.post(new Runnable() {
                        @Override public void run() {
                            if (!panQuarkUrl.isEmpty() || !panBaiduUrl.isEmpty()) {
                                tvPanHint.setText("✅ 网盘高速通道已就绪！\n① 点下方按钮去网盘高速下载「完整资源包.zip」\n② 下完回来点金色按钮，全自动装进游戏！");
                            }
                        }
                    });
                } catch (Exception ignored) {}
            }
        }, "dc-meta-prefetch").start();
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
        if (Build.VERSION.SDK_INT >= 30) return Environment.isExternalStorageManager();
        if (Build.VERSION.SDK_INT >= 23) return checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED;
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
            try { startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)); } catch (Exception ignored) {}
        }
    }

    private boolean isGameInstalled() {
        try { getPackageManager().getPackageInfo(GAME_PKG, 0); return true; }
        catch (Exception e) { return false; }
    }

    private File getGameFilesDir() {
        return new File(Environment.getExternalStorageDirectory(), "Android/data/" + GAME_PKG + "/files");
    }

    private File getFallbackDownloadDir() {
        return new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "DestinyChildMod");
    }

    private static void chmodPath(File f, int mode) {
        if (f == null) return;
        try {
            if (Build.VERSION.SDK_INT >= 21) {
                Os.chmod(f.getAbsolutePath(), mode);
                return;
            }
        } catch (Throwable ignored) {}
        try {
            f.setReadable(true, false);
            f.setWritable(true, false);
            if (f.isDirectory()) f.setExecutable(true, false);
        } catch (Throwable ignored) {}
    }

    private static boolean isWorldAccessible(File f, boolean needExec) {
        if (f == null || !f.exists()) return false;
        try {
            if (Build.VERSION.SDK_INT >= 21) {
                StructStat st = Os.stat(f.getAbsolutePath());
                int mask = needExec ? 0005 : 0004;
                return (st.st_mode & mask) == mask;
            }
        } catch (Throwable ignored) {}
        return f.canRead();
    }

    private int fixDirectTreePermissions(File root, boolean showProgress) {
        if (root == null || !root.exists()) return 0;
        chmodPath(root, 0777);
        int count = 0;
        long lastUi = 0;
        java.util.ArrayDeque<File> stack = new java.util.ArrayDeque<>();
        stack.push(root);
        while (!stack.isEmpty()) {
            File cur = stack.pop();
            File[] children = cur.listFiles();
            if (children == null) continue;
            for (File c : children) {
                if (c.isDirectory()) {
                    chmodPath(c, 0777);
                    stack.push(c);
                } else {
                    chmodPath(c, 0666);
                    count++;
                    if (showProgress) {
                        long now = System.currentTimeMillis();
                        if (now - lastUi >= 400) {
                            final int cNow = count;
                            setUi("正在修复游戏目录权限...", "已处理 " + cNow + " 个文件（仅在卡漫画/乱码时需要）", -1);
                            lastUi = now;
                        }
                    }
                }
            }
        }
        return count;
    }

    private static boolean verifyDirectGameDataReadable(File filesDir) {
        if (filesDir == null || !filesDir.isDirectory()) return false;
        File pack = new File(filesDir, "pack.pck");
        File login = new File(filesDir, "ux/default/login_agreement.mvd");
        File font = new File(filesDir, "font/daum_regular.ttf");
        if (!pack.isFile() || pack.length() < 1000000L) return false;
        if (!login.isFile() || login.length() < 1000L) return false;
        if (!font.isFile() || font.length() < 100000L) return false;
        if (!isWorldAccessible(login, false) || !isWorldAccessible(font, false)) return false;
        String[] dirs = new String[]{"ux", "ux/default", "font", "asset", "bgm", "effect", "sound", "stage", "ui", "ux_default"};
        for (String d : dirs) {
            File df = new File(filesDir, d);
            if (df.isDirectory() && !isWorldAccessible(df, true)) return false;
        }
        return true;
    }

    private boolean canWriteDirectlyToGameDir() {
        try {
            File dir = getGameFilesDir();
            if (!dir.exists()) dir.mkdirs();
            if (!dir.isDirectory()) return false;
            // Probe nested subdir + file AND verify Os.chmod(0777/0666) actually grants world read/exec!
            // On Android 11-16 ROMs (e.g. Honor MagicOS), app-created files default to 0770/0660 owned by
            // installer UID; only use direct write if Os.chmod can actually make them readable by game UID!
            File probeDir = new File(dir, ".dc_probe_dir/sub");
            if (!probeDir.exists()) probeDir.mkdirs();
            if (!probeDir.isDirectory()) return false;
            File probeParent = probeDir.getParentFile();
            chmodPath(probeParent, 0777);
            chmodPath(probeDir, 0777);
            File probeFile = new File(probeDir, "p.txt");
            try (FileOutputStream fos = new FileOutputStream(probeFile)) { fos.write('1'); }
            chmodPath(probeFile, 0666);
            boolean permOk = isWorldAccessible(probeParent, true)
                    && isWorldAccessible(probeDir, true)
                    && isWorldAccessible(probeFile, false);
            probeFile.delete();
            probeDir.delete();
            if (probeParent != null) probeParent.delete();
            return permOk;
        } catch (Exception e) { return false; }
    }

    private boolean isAdbReady() {
        return adbHelper != null && adbHelper.isConnected();
    }

    private boolean hasWorkingSafWrite() {
        if (safTreeUri == null) return false;
        try { return new SafExtractor(getContentResolver(), safTreeUri).probeWrite(); }
        catch (Exception e) { return false; }
    }

    private void requestSafGameDir() {
        try {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                    | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
            if (Build.VERSION.SDK_INT >= 26) {
                Uri initial = Uri.parse("content://com.android.externalstorage.documents/document/primary%3AAndroid%2Fdata%2F" + GAME_PKG + "%2Ffiles");
                intent.putExtra(DocumentsContract.EXTRA_INITIAL_URI, initial);
            }
            startActivityForResult(intent, REQ_SAF_GAME_DIR);
        } catch (Exception e) {
            toast("你的安卓版本较新，请直接用上面的「第 2 步：开启自动安装」！");
        }
    }

    private void copyAdbExtractCommand() {
        String cmd = "DST=/sdcard/Android/data/" + GAME_PKG + "/files; SRC=/sdcard/Download/DestinyChildMod; "
                + "mkdir -p \"$DST\"; "
                + "for z in \"$SRC\"/*.zip; do [ -f \"$z\" ] && unzip -o \"$z\" -d \"$DST\"; done; "
                + "printf '{\"server_addr\":\"" + DEFAULT_SERVER_ADDR + "\",\"patch_addr\":\"" + DEFAULT_PATCH_HOST + "\"}\\n' > \"$DST/config.txt\"; "
                + "am start -n " + GAME_PKG + "/" + GAME_PKG + ".MainActivity";
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (cm != null) {
            cm.setPrimaryClip(ClipData.newPlainText("dc_install_cmd", cmd));
            toast("已复制一键安装命令！");
        }
    }

    private void openFileManagerHelper() {
        for (String pkg : new String[]{"bin.mt.plus", "ru.zdevs.zarchiver"}) {
            Intent i = getPackageManager().getLaunchIntentForPackage(pkg);
            if (i != null) { startActivity(i); return; }
        }
        toast("手机里没装 MT 管理器 / ZArchiver，建议直接点上面「第 2 步：开启自动安装」！");
    }

    private void openExternalPan(String url, String name) {
        if (url == null || url.isEmpty()) {
            toast("网盘链接即将更新；如果你已经从网盘下好了压缩包，直接点下面「手动选压缩包」或金色大按钮就能装！");
            return;
        }
        try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); }
        catch (Exception e) { toast("无法打开链接：" + e.getMessage()); }
    }

    private void pickLocalZipFile() {
        try {
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("*/*");
            startActivityForResult(i, REQ_PICK_LOCAL_ZIP);
        } catch (Exception e) {
            try {
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.setType("*/*");
                startActivityForResult(i, REQ_PICK_LOCAL_ZIP);
            } catch (Exception ex) { toast("打不开文件选择器：" + ex.getMessage()); }
        }
    }

    private static String normalizeServerAddr(String raw) {
        if (raw == null) return DEFAULT_SERVER_ADDR;
        String s = raw.trim();
        if (s.isEmpty()) return DEFAULT_SERVER_ADDR;
        if (!s.startsWith("http://") && !s.startsWith("https://")) {
            s = "http://" + s;
        }
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        if (!s.toLowerCase(Locale.US).endsWith("/gameserver")) {
            s = s + "/GameServer";
        }
        return s + "/";
    }

    private String getActiveServerAddr() {
        if (prefs == null) return DEFAULT_SERVER_ADDR;
        String saved = prefs.getString(PREF_SERVER_ADDR, "");
        return (saved != null && !saved.trim().isEmpty()) ? normalizeServerAddr(saved) : DEFAULT_SERVER_ADDR;
    }

    private void switchServerOnlyAction(final String targetServerAddr) {
        final String addr = normalizeServerAddr(targetServerAddr);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    if (canWriteDirectlyToGameDir()) {
                        File gdir = getGameFilesDir();
                        writeConfigTxt(gdir, addr);
                        appendLog("[极速切服] Direct 写入 config.txt -> " + addr);
                        setUi("🎉 已秒切服务器！", "当前地址：" + addr + "\n仅更新了 config.txt（未扫描资源目录）；玩前请确认关闭「开发者选项/无线调试」（防 00000018），直接启动游戏！", 1000);
                        toast("✅ 已秒切服务器，直接启动游戏！");
                    } else if (isAdbReady()) {
                        adbHelper.writeConfigTxt(GAME_PKG, addr, DEFAULT_PATCH_HOST);
                        appendLog("[极速切服] ADB 写入 config.txt -> " + addr);
                        setUi("🎉 已秒切服务器！", "当前地址：" + addr + "\n玩前请确认关闭「开发者选项/无线调试」（防 00000018），直接启动游戏！", 1000);
                        toast("✅ 已秒切服务器，直接启动游戏！");
                    } else if (hasWorkingSafWrite()) {
                        String content = "{\n\"server_addr\":\"" + addr + "\",\n\"patch_addr\":\"" + DEFAULT_PATCH_HOST + "\"\n}\n";
                        new SafExtractor(getContentResolver(), safTreeUri).writeTextFile("config.txt", content);
                        appendLog("[极速切服] SAF 写入 config.txt -> " + addr);
                        setUi("🎉 已秒切服务器！", "当前地址：" + addr + "\n已更新 config.txt，直接点绿色按钮启动游戏！", 1000);
                        toast("✅ 已秒切服务器！");
                    } else {
                        File dir = getFallbackDownloadDir();
                        dir.mkdirs();
                        writeConfigTxt(dir, addr);
                        setUi("需要目录访问权限才能写入配置", "请先授予「所有文件访问权限」或完成「第 2 步」后再点秒切", 0);
                        toast("请先授予文件权限或完成第 2 步后再点秒切");
                    }
                } catch (Exception e) {
                    toast("切服失败：" + e.getMessage());
                }
            }
        }, "dc-switch").start();
    }

    private void writeConfigTxtAction() {
        final String addr = getActiveServerAddr();
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    if (canWriteDirectlyToGameDir()) {
                        File gdir = getGameFilesDir();
                        writeConfigTxt(gdir, addr);
                        if (verifyDirectGameDataReadable(gdir)) {
                            appendLog("[Direct-修复] 抽检关键文件权限已正常，跳过全盘扫描，已更新 config.txt -> " + addr);
                            setUi("🎉 服务器配置与目录权限均正常！", "当前地址：" + addr + "\n关键文件权限校验通过（无需扫描全盘文件）；直接点绿色按钮开玩！", 1000);
                            toast("✅ 权限本来就正常，已秒更配置！");
                            return;
                        }
                        setUi("正在修复游戏目录权限...", "检测到权限异常，正在逐个修复（完成后自动更新状态）", -1);
                        int fixedFiles = fixDirectTreePermissions(gdir, true);
                        boolean readable = verifyDirectGameDataReadable(gdir);
                        appendLog("[Direct-修复] fixedFiles=" + fixedFiles + " readable=" + readable);
                        if (readable && fixedFiles >= 80000) {
                            setUi("🎉 权限与服务器配置已就绪！", "已切换到 " + addr + " 并修好 " + fixedFiles + " 个文件权限；玩前请关闭「开发者选项/无线调试」（防 00000018），再点绿色按钮开玩！", 1000);
                            toast("✅ 权限与配置已修复，直接启动游戏！");
                        } else {
                            setUi("已更新服务器配置，但游戏数据还不完整", "当前检测到 " + fixedFiles + " 个文件，请点金色按钮安装完整资源包", 500);
                            toast("配置已更新，当前文件数：" + fixedFiles);
                        }
                    } else if (isAdbReady()) {
                        setUi("正在修复游戏目录权限与服务器配置...", "约 2 秒完成（解决卡漫画/文件无法读取）", -1);
                        adbHelper.fixGameDirPermissions(GAME_PKG);
                        adbHelper.writeConfigTxt(GAME_PKG, addr, DEFAULT_PATCH_HOST);
                        WirelessAdbHelper.GameDataStatus st = adbHelper.verifyGameDataReadable(GAME_PKG);
                        appendLog("[修复] " + st.summary);
                        if (st.isCompleteAndReadable()) {
                            setUi("🎉 权限与配置修复成功！", "已校验 " + st.fileCount + " 个文件全部可读，现在直接点绿色按钮启动游戏！", 1000);
                            toast("✅ 权限与服务器配置已修复，直接进游戏！");
                        } else {
                            setUi("已修复服务器配置，但游戏数据还不完整", "当前检测到 " + st.fileCount + " 个文件，请点金色按钮安装完整资源包", 500);
                            toast("配置已修复，但检测到资源不完整（" + st.fileCount + " 文件）");
                        }
                    } else if (hasWorkingSafWrite()) {
                        String content = "{\n\"server_addr\":\"" + addr + "\",\n\"patch_addr\":\"" + DEFAULT_PATCH_HOST + "\"\n}\n";
                        new SafExtractor(getContentResolver(), safTreeUri).writeTextFile("config.txt", content);
                        toast("✅ 已修复服务器连接配置！");
                    } else {
                        File dir = getFallbackDownloadDir();
                        dir.mkdirs();
                        writeConfigTxt(dir, addr);
                        toast("请先完成「第 2 步」开启自动安装后再点修复");
                    }
                } catch (Exception e) {
                    toast("修复失败：" + e.getMessage());
                }
            }
        }, "dc-cfg").start();
    }

    private void refreshState() {
        boolean gameOk = isGameInstalled();
        boolean permOk = hasAllFilesAccess();
        boolean directOk = canWriteDirectlyToGameDir();
        boolean adbOk = !directOk && isAdbReady();
        boolean safOk = !directOk && !adbOk && hasWorkingSafWrite();
        boolean autoReady = directOk || adbOk || safOk;
        WirelessAdbHelper.GameDataStatus adbSt = adbOk ? adbHelper.getLastDataStatus() : null;
        boolean hasPack = new File(getGameFilesDir(), "pack.pck").exists()
                || (adbSt != null && adbSt.isCompleteAndReadable());

        StringBuilder sb = new StringBuilder();
        sb.append("① 游戏本体：").append(gameOk ? "✅ 已安装" : "⬜ 点下面蓝色按钮先装本体").append('\n');
        sb.append("② 自动装入：").append(autoReady ? "✅ 已就绪（下完自动装进游戏）" : "⚡ 可点第 2 步开启自动装入（免手动解压）").append('\n');
        sb.append("③ 游戏数据：").append(hasPack ? "✅ 已装好，直接点绿色按钮开玩！" : "⬜ 选一种方式装完就能玩");

        envBadge.setText(sb.toString());
        btnPerm.setVisibility((!directOk && !permOk) ? View.VISIBLE : View.GONE);
        btnInstallGame.setVisibility(gameOk ? View.GONE : View.VISIBLE);
        cardStepAutoWrite.setVisibility(autoReady ? View.GONE : View.VISIBLE);
        btnLaunch.setVisibility(gameOk ? View.VISIBLE : View.GONE);
        btnSafGrant.setVisibility((!directOk && Build.VERSION.SDK_INT >= 30 && Build.VERSION.SDK_INT <= 33) ? View.VISIBLE : View.GONE);
    }

    private void handlePrimaryAction() {
        if (currentMode == MODE_CLOUD) {
            startCloudOrLanDownload(null);
        } else if (currentMode == MODE_LAN) {
            String custom = etCustomBase.getText().toString().trim();
            while (custom.endsWith("/")) custom = custom.substring(0, custom.length() - 1);
            prefs.edit().putString(PREF_CUSTOM_BASE, custom).apply();
            if (custom.isEmpty()) {
                toast("请先填入电脑上显示的局域网网址（例如 http://192.168.1.100:8899）");
                return;
            }
            startCloudOrLanDownload(custom);
        } else {
            startLocalOrPanImport();
        }
    }

    private List<File> collectCandidateSearchDirs() {
        Set<String> seen = new LinkedHashSet<>();
        List<File> dirs = new ArrayList<>();
        String custom = etLocalDir != null ? etLocalDir.getText().toString().trim() : "";
        if (!custom.isEmpty()) {
            prefs.edit().putString(PREF_LOCAL_DIR, custom).apply();
            addIfDir(dirs, seen, new File(custom));
        }
        File sd = Environment.getExternalStorageDirectory();
        File dl = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
        addIfDir(dirs, seen, getFallbackDownloadDir());
        addIfDir(dirs, seen, dl);
        addIfDir(dirs, seen, new File(dl, "QuarkDownloads"));
        addIfDir(dirs, seen, new File(sd, "QuarkDownloads"));
        addIfDir(dirs, seen, new File(sd, "Quark/Download"));
        addIfDir(dirs, seen, new File(sd, "BaiduNetdisk"));
        addIfDir(dirs, seen, new File(dl, "BaiduNetdisk"));
        addIfDir(dirs, seen, new File(sd, "Download/Browser"));
        return dirs;
    }

    private void addIfDir(List<File> list, Set<String> seen, File f) {
        if (f != null && f.isDirectory() && seen.add(f.getAbsolutePath())) list.add(f);
    }

    private Map<String, File> scanLocalZips() {
        Map<String, File> found = new LinkedHashMap<>();
        String custom = etLocalDir != null ? etLocalDir.getText().toString().trim() : "";
        if (!custom.isEmpty()) {
            File cf = new File(custom);
            if (cf.isFile() && cf.getName().toLowerCase(Locale.US).endsWith(".zip")) {
                found.put(cf.getName(), cf);
            }
        }
        for (File d : collectCandidateSearchDirs()) {
            scanDirRecursive(d, 0, 5, found);
        }
        // If a complete all-in-one bundle (> 5 GB) is present, use ONLY that complete bundle
        // and automatically ignore any leftover partial/incomplete dc_base_*.zip fragments!
        File completeBundle = null;
        for (File f : found.values()) {
            if (f.length() > 5L * 1024L * 1024L * 1024L) {
                if (completeBundle == null || f.length() > completeBundle.length()) {
                    completeBundle = f;
                }
            }
        }
        if (completeBundle != null) {
            Map<String, File> onlyFull = new LinkedHashMap<>();
            onlyFull.put(completeBundle.getName(), completeBundle);
            return onlyFull;
        }
        // Otherwise filter out clearly incomplete partial dc_base_* files (< 400 MB)
        Map<String, File> cleaned = new LinkedHashMap<>();
        for (Map.Entry<String, File> en : found.entrySet()) {
            String low = en.getKey().toLowerCase(Locale.US);
            if (low.startsWith("dc_base_") && en.getValue().length() < 400L * 1024L * 1024L) {
                continue;
            }
            cleaned.put(en.getKey(), en.getValue());
        }
        return cleaned;
    }

    private void scanDirRecursive(File dir, int depth, int maxDepth, Map<String, File> found) {
        if (dir == null || depth > maxDepth || !dir.isDirectory()) return;
        File[] files = dir.listFiles();
        if (files == null) return;
        Arrays.sort(files);
        for (File f : files) {
            if (f.isDirectory()) {
                String dn = f.getName();
                if (!dn.startsWith(".") && !"Android".equals(dn)) {
                    scanDirRecursive(f, depth + 1, maxDepth, found);
                }
                continue;
            }
            if (!f.isFile()) continue;
            String name = f.getName();
            String low = name.toLowerCase(Locale.US);
            if (!low.endsWith(".zip") || low.startsWith(".tmp_")) continue;
            if (low.startsWith("dc_base_") || low.startsWith("dc_mod_patch_")
                    || low.contains("天命之子") || low.contains("destiny-child") || low.contains("destinychild")
                    || f.length() > 500L * 1024L * 1024L) {
                if (!found.containsKey(name) || f.length() > found.get(name).length()) {
                    found.put(name, f);
                }
            }
        }
    }

    private void scanLocalSourcesUi() {
        Map<String, File> found = scanLocalZips();
        if (found.isEmpty()) {
            tvLocalScanResult.setText("还没在下载/网盘目录里找到游戏压缩包；如果存到了别的位置，点上面「直接挑选文件」选中它就行！");
            return;
        }
        long tot = 0L;
        StringBuilder sb = new StringBuilder();
        sb.append("✅ 已自动找到 ").append(found.size()).append(" 个压缩包：\n");
        for (File f : found.values()) {
            tot += f.length();
            sb.append("  • ").append(f.getName())
                    .append(String.format(Locale.US, " (%.1f MB)\n", f.length() / 1048576.0));
        }
        sb.append(String.format(Locale.US, "共 %.2f GB，点下方金色按钮马上装进游戏！", tot / 1073741824.0));
        tvLocalScanResult.setText(sb.toString());
    }

    private void startInstallGameApk() {
        working = true;
        cancelled = false;
        setWorkingUi(true);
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
                        setUi("正在准备《天命之子》游戏本体...", "离线准备中（约 2 秒）", -1);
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
                    } catch (Exception ignored) {}

                    if (!extractedFromAssets) {
                        ParallelDownloader.download(
                                Collections.singletonList(GAME_APK_URL),
                                apkFile, 0, "", dlThreads,
                                makeDlListener(1, 1, "游戏本体", 0, 52800000L)
                        );
                    }
                    if (cancelled) return;
                    setUi("请在弹出的窗口里点「安装」", "装完后点返回回到这里，继续下一步", 1000);
                    ui.post(new Runnable() {
                        @Override public void run() {
                            Uri uri = Uri.parse("content://" + ApkFileProvider.AUTHORITY + "/destiny-child-2.9.5.apk");
                            Intent intent = new Intent(Intent.ACTION_VIEW);
                            intent.setDataAndType(uri, "application/vnd.android.package-archive");
                            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                            startActivity(intent);
                        }
                    });
                } catch (Exception e) {
                    setUi("准备游戏本体失败", String.valueOf(e.getMessage()), 0);
                    appendLog("[ERR] " + e.getMessage());
                } finally {
                    working = false;
                    setWorkingUi(false);
                    ui.post(new Runnable() { @Override public void run() { refreshState(); } });
                }
            }
        }, "dc-apk-install").start();
    }

    private void startCloudOrLanDownload(final String customBase) {
        working = true;
        cancelled = false;
        setWorkingUi(true);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    boolean directOk = canWriteDirectlyToGameDir();
                    boolean adbOk = !directOk && isAdbReady();
                    boolean safOk = !directOk && !adbOk && hasWorkingSafWrite();
                    SafExtractor saf = safOk ? new SafExtractor(getContentResolver(), safTreeUri) : null;
                    boolean canExtract = directOk || adbOk || safOk;

                    File targetDir = directOk ? getGameFilesDir() : getFallbackDownloadDir();
                    if (!targetDir.exists()) targetDir.mkdirs();

                    setUi("正在连接服务器获取最新资源...", "请稍候几秒", -1);
                    JSONObject manifest = fetchManifest(customBase);
                    String serverAddr = prefs.contains(PREF_SERVER_ADDR) ? getActiveServerAddr() : manifest.optString("server_addr", DEFAULT_SERVER_ADDR);
                    JSONArray parts = manifest.optJSONArray("parts");
                    if (parts == null || parts.length() == 0) throw new IOException("未能获取到下载清单，请检查网络");

                    Map<String, File> localCache = scanLocalZips();
                    JSONObject installed = loadState(targetDir);
                    List<JSONObject> todo = new ArrayList<>();
                    long totalTodo = 0L;
                    for (int i = 0; i < parts.length(); i++) {
                        JSONObject p = parts.getJSONObject(i);
                        String pid = p.getString("id");
                        String sha = p.optString("sha256", "");
                        long sz = p.optLong("size", 0L);
                        if (!sha.isEmpty() && sha.equalsIgnoreCase(installed.optString(pid, ""))) {
                            if (!canExtract && !new File(targetDir, p.getString("filename")).exists()) {
                                // missing
                            } else if (directOk && pid.contains("patch") && !new File(targetDir, "pack.pck").exists()) {
                                // missing
                            } else {
                                continue;
                            }
                        }
                        todo.add(p);
                        totalTodo += Math.max(1L, sz);
                    }

                    if (todo.isEmpty()) {
                        writeConfigAllModes(directOk, adbOk, saf, targetDir, serverAddr);
                        setUi("✅ 全部资源已经是最新啦！", canExtract ? "直接点下面绿色按钮「启动《天命之子》」开玩！" : "已保存到 Download/DestinyChildMod", 1000);
                        return;
                    }

                    long doneBefore = 0L;
                    for (int idx = 0; idx < todo.size(); idx++) {
                        if (cancelled) return;
                        JSONObject p = todo.get(idx);
                        String pid = p.getString("id");
                        final String fn = p.getString("filename");
                        long sz = p.optLong("size", 0L);
                        String sha = p.optString("sha256", "");
                        final int pNum = idx + 1, pTot = todo.size();

                        List<String> urls = buildPartUrls(p, customBase);
                        File zipFile = canExtract ? new File(getDownloadTempDir(targetDir), ".tmp_" + fn) : new File(targetDir, fn);

                        boolean reusedLocal = false;
                        File pre = localCache.get(fn);
                        if (pre != null && pre.isFile() && (sz <= 0 || pre.length() == sz)) {
                            setUi(String.format(Locale.US, "发现本地已有第 %d/%d 个包，正在核对...", pNum, pTot), "核对完可免下载直接装", -1);
                            if (ParallelDownloader.verifySha256(pre, sha, makeDlListener(pNum, pTot, fn, doneBefore, totalTodo))) {
                                zipFile = pre;
                                reusedLocal = true;
                            }
                        }

                        if (!reusedLocal) {
                            ParallelDownloader.download(urls, zipFile, sz, sha, dlThreads, makeDlListener(pNum, pTot, fn, doneBefore, totalTodo));
                            if (cancelled) return;
                        }

                        if (directOk) {
                            setUi(String.format(Locale.US, "正在自动装入第 %d/%d 个包...", pNum, pTot), "请保持在本界面不要关闭", -1);
                            extractZipDirect(zipFile, targetDir, pNum, pTot, fn);
                            writeConfigTxt(targetDir, serverAddr);
                            if (!reusedLocal) zipFile.delete();
                        } else if (adbOk) {
                            setUi(String.format(Locale.US, "正在自动写入游戏第 %d/%d 个包...", pNum, pTot), "请保持在本界面不要关闭", -1);
                            adbHelper.extractZipFile(zipFile, GAME_PKG, new WirelessAdbHelper.ExtractCallback() {
                                @Override public void onProgress(int count, int totalFiles, String lastFile) {
                                    int perm = totalFiles > 0 ? (count * 1000) / totalFiles : -1;
                                    String info = totalFiles > 0 ? ("已装入 " + count + " / " + totalFiles + " 个文件") : ("已装入 " + count + " 个文件...");
                                    setUi(String.format(Locale.US, "正在自动写入游戏第 %d/%d 个包...", pNum, pTot), info, perm);
                                }
                                @Override public boolean isCancelled() { return cancelled; }
                            });
                            adbHelper.writeConfigTxt(GAME_PKG, serverAddr, DEFAULT_PATCH_HOST);
                            if (!reusedLocal) zipFile.delete();
                        } else if (safOk && saf != null) {
                            setUi(String.format(Locale.US, "正在自动写入游戏第 %d/%d 个包...", pNum, pTot), "请保持在本界面不要关闭", -1);
                            saf.extractZip(zipFile, new SafExtractor.Callback() {
                                @Override public void onFileExtracted(int count) {
                                    setUi(String.format(Locale.US, "正在自动写入游戏第 %d/%d 个包...", pNum, pTot), "已装入 " + count + " 个文件...", -1);
                                }
                                @Override public boolean isCancelled() { return cancelled; }
                            });
                            writeConfigAllModes(false, false, saf, targetDir, serverAddr);
                            if (!reusedLocal) zipFile.delete();
                        }

                        installed.put(pid, sha);
                        saveState(targetDir, installed);
                        doneBefore += Math.max(1L, sz);
                    }

                    writeConfigAllModes(directOk, adbOk, saf, targetDir, serverAddr);
                    if (canExtract) {
                        setUi("🎉 全部安装完成！", "如曾开启过「无线调试/开发者选项」，请先去系统设置将其关闭（防 00000018），再点下方绿色按钮开玩！", 1000);
                    } else {
                        setUi("✅ 全部文件已下载完毕！", "点上方「第 2 步：开启自动安装」输一次 6 位数字，即可自动装进游戏！", 1000);
                    }
                } catch (Exception e) {
                    if (cancelled) {
                        setUi("已暂停下载", "进度已保存，随时点按钮接着下", 0);
                    } else {
                        setUi("下载遇到波动（进度已保留，直接再点一次继续）", String.valueOf(e.getMessage()), 0);
                        appendLog("[ERR] " + e.getMessage());
                    }
                } finally {
                    working = false;
                    setWorkingUi(false);
                    ui.post(new Runnable() { @Override public void run() { refreshState(); } });
                }
            }
        }, "dc-cloud-dl").start();
    }

    private void startLocalOrPanImport() {
        working = true;
        cancelled = false;
        setWorkingUi(true);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    boolean directOk = canWriteDirectlyToGameDir();
                    boolean adbOk = !directOk && isAdbReady();
                    boolean safOk = !directOk && !adbOk && hasWorkingSafWrite();
                    SafExtractor saf = safOk ? new SafExtractor(getContentResolver(), safTreeUri) : null;
                    File targetDir = directOk ? getGameFilesDir() : getFallbackDownloadDir();
                    if (!targetDir.exists()) targetDir.mkdirs();

                    setUi("正在全盘搜索已下载的资源压缩包...", "扫描下载目录 / 百度网盘 / 夸克网盘及子文件夹...", -1);
                    Map<String, File> found = scanLocalZips();

                    // Also search via Wireless ADB (finds files inside /sdcard/Android/data/com.baidu.netdisk/ too!)
                    List<String> remoteOnlyPaths = new ArrayList<>();
                    if (adbOk) {
                        for (String rp : adbHelper.findRemoteZipsViaAdb()) {
                            File rf = new File(rp);
                            String fn = rf.getName();
                            if (!found.containsKey(fn)) {
                                if (rf.isFile() && rf.canRead()) {
                                    found.put(fn, rf);
                                } else {
                                    remoteOnlyPaths.add(rp);
                                }
                            }
                        }
                    }

                    if (found.isEmpty() && remoteOnlyPaths.isEmpty()) {
                        throw new IOException("还没找到网盘下好的压缩包！\n① 请先点顶部「允许访问手机文件」权限；\n② 或点「直接挑选文件」手动选中你下载好的 .zip 压缩包！");
                    }

                    List<File> zips = new ArrayList<>(found.values());
                    int totalZips = zips.size() + remoteOnlyPaths.size();
                    if (!directOk && !adbOk && !safOk) {
                        writeConfigTxt(targetDir, DEFAULT_SERVER_ADDR);
                        setUi("✅ 已找到压缩包（" + totalZips + " 个）！",
                                "请先点上面的「第 2 步：点我开启自动安装」输一次 6 位数字，再点金色按钮就能自动装进游戏！",
                                1000);
                        return;
                    }

                    // Fast repair path for BOTH directOk (Honor/MagicOS MANAGE_EXTERNAL_STORAGE) and adbOk:
                    // If 80k+ files are already extracted on disk and only had 0770/0660 permissions from an older
                    // installer, fix all permissions in ~2 seconds instead of re-extracting 9.1 GB!
                    if (zips.size() == 1 && remoteOnlyPaths.isEmpty() && zips.get(0).length() > 5_000_000_000L) {
                        if (directOk) {
                            File gdir = getGameFilesDir();
                            if (verifyDirectGameDataReadable(gdir)) {
                                writeConfigTxt(gdir, getActiveServerAddr());
                                appendLog("[Direct-检查] 已有游戏数据权限正常，已秒更 config.txt");
                                setUi("🎉 游戏数据已就绪并更新服务器配置！", "关键文件校验通过，已跳过重复解压与扫描；玩前请关闭「开发者选项/无线调试」（防 00000018），再点绿色按钮开玩！", 1000);
                                return;
                            }
                            if (new File(gdir, "pack.pck").length() > 1000000L) {
                                setUi("正在修复已有游戏目录权限...", "检测到旧版权限异常，正在修复（免重复解压 9.1 GB）", -1);
                                int fixedFiles = fixDirectTreePermissions(gdir, true);
                                boolean readable = verifyDirectGameDataReadable(gdir);
                                appendLog("[Direct-检查] files=" + fixedFiles + " readable=" + readable);
                                if (readable && fixedFiles >= 80000) {
                                    writeConfigTxt(gdir, getActiveServerAddr());
                                    setUi("🎉 已切换服务器并修复权限！", "检测到 " + fixedFiles + " 个文件完整可读；玩前请先关闭手机「开发者选项/无线调试」（防 00000018），再点绿色按钮开玩！", 1000);
                                    return;
                                }
                            }
                        } else if (adbOk) {
                            setUi("正在检查已有游戏数据与目录权限...", "若已完整解压将 2 秒自动修复，免重复等待", -1);
                            WirelessAdbHelper.GameDataStatus existing = adbHelper.repairAndVerifyGameData(GAME_PKG);
                            appendLog("[检查] 现有数据状态: " + existing.summary);
                            if (existing.isCompleteAndReadable()) {
                                writeConfigAllModes(false, true, null, targetDir, DEFAULT_SERVER_ADDR);
                                setUi("🎉 游戏数据已完整并修复权限！", "检测到 " + existing.fileCount + " 个文件全部可读，直接点绿色按钮「启动《天命之子》」开玩！", 1000);
                                return;
                            }
                        }
                    }

                    int stepIdx = 0;
                    for (File z : zips) {
                        if (cancelled) return;
                        stepIdx++;
                        final String fn = z.getName();
                        final int curIdx = stepIdx, tot = totalZips;
                        appendLog("[Local] 准备装入: " + z.getAbsolutePath());
                        setUi(String.format(Locale.US, "正在自动装入第 %d/%d 个压缩包...", curIdx, tot), "离线高速安装中，请保持前台", (stepIdx - 1) * 1000 / Math.max(1, tot));
                        if (directOk) {
                            extractZipDirect(z, targetDir, curIdx, tot, fn);
                        } else if (adbOk) {
                            adbHelper.extractZipFile(z, GAME_PKG, new WirelessAdbHelper.ExtractCallback() {
                                @Override public void onProgress(int count, int totalFiles, String lastFile) {
                                    int perm = totalFiles > 0 ? (count * 1000) / totalFiles : -1;
                                    String info = totalFiles > 0 ? ("已装入 " + count + " / " + totalFiles + " 个文件 (" + (count * 100 / totalFiles) + "%)") : ("已装入 " + count + " 个文件...");
                                    setUi(String.format(Locale.US, "正在自动装入第 %d/%d 个压缩包...", curIdx, tot), info, perm);
                                }
                                @Override public boolean isCancelled() { return cancelled; }
                            });
                        } else {
                            saf.extractZip(z, new SafExtractor.Callback() {
                                @Override public void onFileExtracted(int count) {
                                    setUi(String.format(Locale.US, "正在自动装入第 %d/%d 个压缩包...", curIdx, tot), "已装入 " + count + " 个文件...", -1);
                                }
                                @Override public boolean isCancelled() { return cancelled; }
                            });
                        }
                    }

                    for (String rp : remoteOnlyPaths) {
                        if (cancelled) return;
                        stepIdx++;
                        final int curIdx = stepIdx, tot = totalZips;
                        appendLog("[ADB-Local] 透扫百度/夸克私有目录装入: " + rp);
                        setUi(String.format(Locale.US, "正在自动装入网盘压缩包 (%d/%d)...", curIdx, tot), "直接读取网盘目录解压中，请保持前台...", -1);
                        adbHelper.extractRemoteZipDirectly(rp, GAME_PKG, new WirelessAdbHelper.ExtractCallback() {
                            @Override public void onProgress(int count, int totalFiles, String lastFile) {
                                setUi(String.format(Locale.US, "正在自动装入网盘压缩包 (%d/%d)...", curIdx, tot), "已装入 " + count + " 个文件...", -1);
                            }
                            @Override public boolean isCancelled() { return cancelled; }
                        });
                    }

                    writeConfigAllModes(directOk, adbOk, saf, targetDir, getActiveServerAddr());
                    setUi("🎉 全部安装完成！", "如曾开启过「无线调试/开发者选项」，请先去系统设置将其关闭（防 00000018），再点下方绿色按钮开玩！", 1000);
                } catch (Exception e) {
                    setUi("提示", String.valueOf(e.getMessage()), 0);
                    appendLog("[ERR] " + e.getMessage());
                } finally {
                    working = false;
                    setWorkingUi(false);
                    ui.post(new Runnable() { @Override public void run() { refreshState(); } });
                }
            }
        }, "dc-local-import").start();
    }

    private void startImportPickedZipUri(final Uri zipUri) {
        working = true;
        cancelled = false;
        setWorkingUi(true);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    boolean directOk = canWriteDirectlyToGameDir();
                    boolean adbOk = !directOk && isAdbReady();
                    boolean safOk = !directOk && !adbOk && hasWorkingSafWrite();
                    SafExtractor saf = safOk ? new SafExtractor(getContentResolver(), safTreeUri) : null;
                    if (!directOk && !adbOk && !safOk) {
                        throw new IOException("请先点上面的「第 2 步：开启自动安装」输一次 6 位数字，再选压缩包就能全自动装进游戏！");
                    }
                    File targetDir = directOk ? getGameFilesDir() : getFallbackDownloadDir();
                    if (!targetDir.exists()) targetDir.mkdirs();

                    setUi("正在把所选压缩包装进游戏...", "离线高速装入中，请保持前台不要切走", -1);
                    if (directOk) {
                        try (InputStream is = getContentResolver().openInputStream(zipUri)) {
                            if (is == null) throw new IOException("打不开所选压缩包");
                            extractZipStreamDirect(is, targetDir, 1, 1, "游戏资源包");
                        }
                    } else if (adbOk) {
                        try (InputStream is = getContentResolver().openInputStream(zipUri)) {
                            if (is == null) throw new IOException("打不开所选压缩包");
                            adbHelper.extractZipStream(new BufferedInputStream(is, 131072), GAME_PKG, new WirelessAdbHelper.ExtractCallback() {
                                @Override public void onProgress(int count, int totalFiles, String lastFile) {
                                    setUi("正在自动装进游戏...", "已装入 " + count + " 个文件...", -1);
                                }
                                @Override public boolean isCancelled() { return cancelled; }
                            });
                        }
                    } else if (saf != null) {
                        File tmp = new File(getExternalCacheDir() != null ? getExternalCacheDir() : getCacheDir(), "picked_import.zip");
                        try (InputStream is = getContentResolver().openInputStream(zipUri);
                             BufferedOutputStream bos = new BufferedOutputStream(new FileOutputStream(tmp), 131072)) {
                            byte[] b = new byte[131072];
                            int n;
                            while ((n = is.read(b)) != -1) {
                                if (cancelled) return;
                                bos.write(b, 0, n);
                            }
                        }
                        saf.extractZip(tmp, new SafExtractor.Callback() {
                            @Override public void onFileExtracted(int count) {
                                setUi("正在自动装进游戏...", "已装入 " + count + " 个文件...", -1);
                            }
                            @Override public boolean isCancelled() { return cancelled; }
                        });
                        tmp.delete();
                    }
                    writeConfigAllModes(directOk, adbOk, saf, targetDir, getActiveServerAddr());
                    setUi("🎉 全部安装完成！", "如曾开启过「无线调试/开发者选项」，请先去系统设置将其关闭（防 00000018），再点下方绿色按钮开玩！", 1000);
                } catch (Exception e) {
                    setUi("提示", String.valueOf(e.getMessage()), 0);
                    appendLog("[ERR] " + e.getMessage());
                } finally {
                    working = false;
                    setWorkingUi(false);
                    ui.post(new Runnable() { @Override public void run() { refreshState(); } });
                }
            }
        }, "dc-pick-zip").start();
    }

    private File getDownloadTempDir(File fallback) {
        File extCache = getExternalCacheDir();
        if (extCache != null) {
            if (!extCache.exists()) extCache.mkdirs();
            return extCache;
        }
        return fallback;
    }

    private List<String> buildPartUrls(JSONObject part, String customBase) {
        List<String> urls = new ArrayList<>();
        String fn = part.optString("filename", "");
        if (customBase != null && !customBase.isEmpty() && !fn.isEmpty()) urls.add(customBase + "/" + fn);
        JSONArray mirrors = part.optJSONArray("urls");
        if (mirrors != null) {
            for (int i = 0; i < mirrors.length(); i++) {
                String u = mirrors.optString(i, "").trim();
                if (!u.isEmpty() && !urls.contains(u)) urls.add(u);
            }
        }
        String primary = part.optString("url", "").trim();
        if (!primary.isEmpty() && !urls.contains(primary)) urls.add(primary);
        String r2Fallback = DEFAULT_R2_BASE + "/" + fn;
        if (!fn.isEmpty() && !urls.contains(r2Fallback)) urls.add(r2Fallback);
        return urls;
    }

    private ParallelDownloader.ProgressListener makeDlListener(
            final int partNum, final int partTotal, final String fn,
            final long doneBefore, final long totalBytes
    ) {
        return new ParallelDownloader.ProgressListener() {
            @Override
            public void onProgress(long currentPartBytes, long partTotalBytes, double speedMBps, int activeThreads) {
                double pct = (currentPartBytes * 100.0) / Math.max(1L, partTotalBytes);
                int overall = (int) (((doneBefore + currentPartBytes) * 1000L) / Math.max(1L, totalBytes));
                String etaStr = "";
                if (speedMBps > 0.05) {
                    long remBytes = Math.max(0L, (totalBytes - doneBefore - currentPartBytes));
                    long etaSec = (long) ((remBytes / 1048576.0) / speedMBps);
                    etaStr = String.format(Locale.US, " · 约剩 %d 分 %02d 秒", etaSec / 60, etaSec % 60);
                }
                setUi(
                        String.format(Locale.US, "正在下载第 %d/%d 个包 (%.1f%%)", partNum, partTotal, pct),
                        String.format(Locale.US, "速度 %.2f MB/s · %.0f / %.0f MB%s",
                                speedMBps, currentPartBytes / 1048576.0, partTotalBytes / 1048576.0, etaStr),
                        overall
                );
            }

            @Override public void onStatus(String title, String detail) { setUi(title, detail, -1); }
            @Override public boolean isCancelled() { return cancelled; }
        };
    }

    private void writeConfigAllModes(boolean directOk, boolean adbOk, SafExtractor saf, File fallbackDir, String serverAddr) {
        String addr = (serverAddr != null && !serverAddr.trim().isEmpty()) ? serverAddr.trim() : DEFAULT_SERVER_ADDR;
        String content = "{\n\"server_addr\":\"" + addr + "\",\n\"patch_addr\":\"" + DEFAULT_PATCH_HOST + "\"\n}\n";
        if (directOk) writeConfigTxt(getGameFilesDir(), addr);
        else if (adbOk) { try { adbHelper.writeConfigTxt(GAME_PKG, addr, DEFAULT_PATCH_HOST); } catch (Exception ignored) {} }
        else if (saf != null) { try { saf.writeTextFile("config.txt", content); } catch (Exception ignored) {} }
        else if (fallbackDir != null) writeConfigTxt(fallbackDir, addr);
    }

    private void writeConfigTxt(File filesDir, String serverAddr) {
        try {
            if (!filesDir.exists()) filesDir.mkdirs();
            String addr = (serverAddr != null && !serverAddr.trim().isEmpty()) ? serverAddr.trim() : DEFAULT_SERVER_ADDR;
            String content = "{\n\"server_addr\":\"" + addr + "\",\n\"patch_addr\":\"" + DEFAULT_PATCH_HOST + "\"\n}\n";
            File cfg = new File(filesDir, "config.txt");
            try (FileOutputStream fos = new FileOutputStream(cfg)) {
                fos.write(content.getBytes(StandardCharsets.UTF_8));
            }
            chmodPath(cfg, 0666);
        } catch (Exception ignored) {}
    }

    private JSONObject fetchManifest(String customBase) throws Exception {
        List<String> candidates = new ArrayList<>();
        if (customBase != null && !customBase.isEmpty()) candidates.add(customBase + "/manifest.json");
        candidates.add(MANIFEST_PRIMARY);
        candidates.add(MANIFEST_FALLBACK);
        Exception lastErr = null;
        for (String u : candidates) {
            try {
                HttpURLConnection conn = ParallelDownloader.openConn(u, 0, -1);
                try {
                    int code = conn.getResponseCode();
                    if (code < 200 || code >= 300) throw new IOException("网络错误 " + code);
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
                } finally { conn.disconnect(); }
            } catch (Exception e) { lastErr = e; }
        }
        throw (lastErr != null ? lastErr : new IOException("连接服务器失败，请检查网络"));
    }

    private static void ensureWorldWritableDirs(File destRoot, File dir, Set<String> chmodDone) {
        if (dir == null) return;
        java.util.ArrayList<File> chain = new java.util.ArrayList<>();
        File cur = dir;
        String rootPath = destRoot.getAbsolutePath();
        while (cur != null && !cur.getAbsolutePath().equals(rootPath)) {
            if (chmodDone.contains(cur.getAbsolutePath())) break;
            chain.add(cur);
            cur = cur.getParentFile();
        }
        if (!dir.exists()) dir.mkdirs();
        for (int i = chain.size() - 1; i >= 0; i--) {
            File d = chain.get(i);
            if (d.isDirectory()) {
                chmodPath(d, 0777);
                chmodDone.add(d.getAbsolutePath());
            }
        }
    }

    private int extractZipDirect(File zipFile, File destRoot, int partNum, int partTotal, String fn) throws IOException {
        chmodPath(destRoot, 0777);
        String rootCanon = destRoot.getCanonicalPath() + File.separator;
        byte[] buf = new byte[65536];
        int count = 0;
        long lastUi = 0;
        Set<String> chmodDirs = new HashSet<>();
        try (ZipFile zf = new ZipFile(zipFile)) {
            int totalEntries = zf.size();
            Enumeration<? extends ZipEntry> en = zf.entries();
            while (en.hasMoreElements()) {
                if (cancelled) return count;
                ZipEntry entry = en.nextElement();
                String name = entry.getName().replace('\\', '/');
                while (name.startsWith("/")) name = name.substring(1);
                if (name.startsWith("files/")) name = name.substring(6);
                if (name.isEmpty() || name.contains("..")) continue;
                File out = new File(destRoot, name);
                if (!out.getCanonicalPath().startsWith(rootCanon)) continue;
                if (entry.isDirectory()) {
                    ensureWorldWritableDirs(destRoot, out, chmodDirs);
                } else {
                    ensureWorldWritableDirs(destRoot, out.getParentFile(), chmodDirs);
                    try (InputStream eis = zf.getInputStream(entry);
                         BufferedOutputStream bos = new BufferedOutputStream(new FileOutputStream(out), 65536)) {
                        int n;
                        while ((n = eis.read(buf)) != -1) bos.write(buf, 0, n);
                    }
                    chmodPath(out, 0666);
                    count++;
                    long now = System.currentTimeMillis();
                    if (now - lastUi >= 300 || count == totalEntries) {
                        int perm = totalEntries > 0 ? (count * 1000) / totalEntries : -1;
                        String info = totalEntries > 0
                                ? ("已装入 " + count + " / " + totalEntries + " 个文件 (" + (count * 100 / totalEntries) + "%)")
                                : ("已装入 " + count + " 个文件...");
                        setUi(String.format(Locale.US, "正在自动装入第 %d/%d 个包...", partNum, partTotal), info, perm);
                        lastUi = now;
                    }
                }
            }
        }
        if (!cancelled && zipFile.length() > 5_000_000_000L) {
            if (!verifyDirectGameDataReadable(destRoot)) {
                fixDirectTreePermissions(destRoot, true);
                if (!verifyDirectGameDataReadable(destRoot)) {
                    throw new IOException("完整包解压后权限校验未通过，请改用无线调试模式重装");
                }
            }
        }
        return count;
    }

    private int extractZipStreamDirect(InputStream rawIs, File destRoot, int partNum, int partTotal, String fn) throws IOException {
        chmodPath(destRoot, 0777);
        String rootCanon = destRoot.getCanonicalPath() + File.separator;
        byte[] buf = new byte[65536];
        int count = 0;
        long lastUi = 0;
        Set<String> chmodDirs = new HashSet<>();
        try (ZipInputStream zis = new ZipInputStream(rawIs)) {
            ZipEntry entry;
            while ((entry = zis.getNextEntry()) != null) {
                if (cancelled) return count;
                String name = entry.getName().replace('\\', '/');
                while (name.startsWith("/")) name = name.substring(1);
                if (name.startsWith("files/")) name = name.substring(6);
                if (name.isEmpty() || name.contains("..")) { zis.closeEntry(); continue; }
                File out = new File(destRoot, name);
                if (!out.getCanonicalPath().startsWith(rootCanon)) { zis.closeEntry(); continue; }
                if (entry.isDirectory()) {
                    ensureWorldWritableDirs(destRoot, out, chmodDirs);
                } else {
                    ensureWorldWritableDirs(destRoot, out.getParentFile(), chmodDirs);
                    try (BufferedOutputStream bos = new BufferedOutputStream(new FileOutputStream(out), 65536)) {
                        int n;
                        while ((n = zis.read(buf)) != -1) bos.write(buf, 0, n);
                    }
                    chmodPath(out, 0666);
                    count++;
                    long now = System.currentTimeMillis();
                    if (now - lastUi >= 400) {
                        final int c = count;
                        setUi(String.format(Locale.US, "正在自动装入第 %d/%d 个包...", partNum, partTotal),
                                "已装入 " + c + " 个文件...", -1);
                        lastUi = now;
                    }
                }
                zis.closeEntry();
            }
        }
        return count;
    }

    private void launchGame() {
        try {
            Intent i = getPackageManager().getLaunchIntentForPackage(GAME_PKG);
            if (i == null) { setUi("还没安装游戏本体", "先点最上面的「第 1 步」安装游戏本体", 0); return; }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) { setUi("启动游戏失败", String.valueOf(e.getMessage()), 0); }
    }

    private void appendLog(final String line) {
        ui.post(new Runnable() {
            @Override public void run() {
                if (logBuf.length() > 3500) logBuf.delete(0, 1200);
                logBuf.append(line).append('\n');
                if (logTv != null) logTv.setText(logBuf.toString());
            }
        });
    }

    private void setUi(final String st, final String dt, final int permille) {
        ui.post(new Runnable() {
            @Override public void run() {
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

    private void setWorkingUi(final boolean isWork) {
        ui.post(new Runnable() {
            @Override public void run() {
                btnPrimaryAction.setEnabled(!isWork);
                btnInstallGame.setEnabled(!isWork);
                btnPerm.setEnabled(!isWork);
                btnLaunch.setEnabled(!isWork);
                btnPrimaryAction.setAlpha(isWork ? 0.45f : 1.0f);
                btnInstallGame.setAlpha(isWork ? 0.45f : 1.0f);
                btnLaunch.setAlpha(isWork ? 0.45f : 1.0f);
                btnCancel.setVisibility(isWork ? View.VISIBLE : View.GONE);
            }
        });
    }

    private void toast(final String msg) {
        ui.post(new Runnable() {
            @Override public void run() { Toast.makeText(InstallerActivity.this, msg, Toast.LENGTH_LONG).show(); }
        });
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
            tmp.renameTo(dst);
        } catch (Exception ignored) {}
    }
}
