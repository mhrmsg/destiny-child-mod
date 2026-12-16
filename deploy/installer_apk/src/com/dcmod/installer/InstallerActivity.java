package com.dcmod.installer;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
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
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

public class InstallerActivity extends Activity {
    private static final String GAME_PKG = "com.NextFloor.DestinyChild";
    private static final String GAME_APK_URL = "https://res.example.com/destiny-child-2.9.5.apk";
    private static final String MANIFEST_PRIMARY = "https://dc.example.com/api/datapack/manifest";
    private static final String MANIFEST_FALLBACK = "https://res.example.com/manifest.json";
    private static final String DEFAULT_SERVER_ADDR = "https://dc.example.com/GameServer/";
    private static final String DEFAULT_PATCH_HOST = "res.example.com";
    private static final String DEFAULT_R2_BASE = "https://res.example.com";
    private static final String STATE_FILE = ".dc_r2_installed.json";

    private static final int REQ_PERM = 1001;
    private static final int REQ_SAF_GAME_DIR = 1002;
    private static final int REQ_PICK_LOCAL_ZIP = 1003;

    private static final int MODE_CLOUD = 0;
    private static final int MODE_PAN = 1;
    private static final int MODE_LOCAL = 2;
    private static final int MODE_LAN = 3;

    private static final String PREFS = "dc_installer_v2";
    private static final String PREF_THREADS = "threads";
    private static final String PREF_CUSTOM_BASE = "custom_base";
    private static final String PREF_LOCAL_DIR = "local_dir";
    private static final String PREF_SAF_URI = "saf_tree_uri";

    private SharedPreferences prefs;
    private Handler ui;

    private TextView envBadge;
    private TextView statusTv;
    private TextView detailTv;
    private TextView logTv;
    private ProgressBar progressBar;

    private Button btnPerm;
    private Button btnInstallGame;
    private Button btnPrimaryAction;
    private Button btnCancel;
    private Button btnLaunch;

    // Mode tabs & panels
    private final Button[] tabBtns = new Button[4];
    private LinearLayout panelCloud;
    private LinearLayout panelPan;
    private LinearLayout panelLocal;
    private LinearLayout panelLan;
    private LinearLayout panelAdvanced;
    private Button btnToggleAdvanced;

    // Cloud controls
    private TextView tvThreadInfo;
    private final Button[] threadBtns = new Button[4];
    private final int[] threadChoices = new int[]{4, 8, 12, 16};

    // Pan controls
    private TextView tvPanHint;
    private Button btnOpenQuark;
    private Button btnOpenBaidu;
    private Button btnPanScan;

    // Local controls
    private EditText etLocalDir;
    private TextView tvLocalScanResult;

    // LAN / custom mirror controls
    private EditText etCustomBase;

    // Advanced write mode controls
    private Button btnSafGrant;
    private TextView tvAdvWriteHint;

    private int currentMode = MODE_CLOUD;
    private int dlThreads = 12;
    private Uri safTreeUri = null;
    private String panQuarkUrl = "";
    private String panBaiduUrl = "";
    private volatile boolean working = false;
    private volatile boolean cancelled = false;
    private final StringBuilder logBuf = new StringBuilder();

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
        buildUi();
        requestBasicPermsIfNeeded();
        refreshState();
        prefetchRemoteMetaAsync();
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
                appendLog("[SAF] 已保存目录直写授权: " + uri.getLastPathSegment());
                toast("已获取目录直写授权！");
            } catch (Exception e) {
                appendLog("[SAF] 授权失败: " + e.getMessage());
                toast("目录授权失败：" + e.getMessage());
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
        root.setPadding(pad, (int) (26 * dp), pad, (int) (24 * dp));

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int cpad = (int) (16 * dp);
        card.setPadding(cpad, cpad, cpad, cpad);
        card.setBackground(roundRect("#151A28", "#4A3D24", 14 * dp, Math.max(1, (int) (1.5f * dp))));

        // Header
        TextView title = new TextView(this);
        title.setText("天命之子 修改版 · 安装器 v2.0");
        title.setTextColor(Color.parseColor("#F5C451"));
        title.setTextSize(19.5f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.CENTER);
        card.addView(title);

        TextView sub = new TextView(this);
        sub.setText("内置纯净 2.9.5 游戏本体 · 多线程云端 / 网盘 / 本地 / 局域网全方式支持");
        sub.setTextColor(Color.parseColor("#9AA7C0"));
        sub.setTextSize(11.8f);
        sub.setGravity(Gravity.CENTER);
        card.addView(sub, marginLp(dp, 5, 12));

        // Status badge
        envBadge = new TextView(this);
        envBadge.setTextColor(Color.parseColor("#D8E2F4"));
        envBadge.setTextSize(12.2f);
        envBadge.setLineSpacing(2 * dp, 1.0f);
        envBadge.setPadding((int) (12 * dp), (int) (10 * dp), (int) (12 * dp), (int) (10 * dp));
        envBadge.setBackground(roundRect("#0F1320", "#2A334A", 10 * dp, 1));
        card.addView(envBadge, marginLp(dp, 0, 12));

        // Permission & Step 1 (Install embedded APK)
        btnPerm = makeBtn("授予「所有文件访问权限」（建议先点）", "#374466", "#EEF2FF", dp);
        btnPerm.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openAllFilesPermission(); }
        });
        card.addView(btnPerm, marginLp(dp, 0, 8));

        btnInstallGame = makeBtn("步骤 1：一键安装内置《天命之子》游戏本体（50MB 免下载）", "#3B5EA8", "#FFFFFF", dp);
        btnInstallGame.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!working) startInstallGameApk(); }
        });
        card.addView(btnInstallGame, marginLp(dp, 0, 10));

        // Section title: Step 2 Mode Selector
        TextView sec2 = new TextView(this);
        sec2.setText("步骤 2：选择游戏资源获取方式（约 9.1 GB）");
        sec2.setTextColor(Color.parseColor("#E6ECF8"));
        sec2.setTextSize(13.5f);
        sec2.setTypeface(Typeface.DEFAULT_BOLD);
        card.addView(sec2, marginLp(dp, 4, 8));

        // 4 Mode Tabs in 2x2 grid for clean readability on any phone width
        String[] tabLabels = new String[]{
                "🚀 云端多线程",
                "☁️ 夸克/百度网盘",
                "📂 本地资源导入",
                "📡 局域网/镜像"
        };
        for (int row = 0; row < 2; row++) {
            LinearLayout tabRow = new LinearLayout(this);
            tabRow.setOrientation(LinearLayout.HORIZONTAL);
            for (int col = 0; col < 2; col++) {
                final int modeIdx = row * 2 + col;
                Button tb = new Button(this);
                tb.setText(tabLabels[modeIdx]);
                tb.setTextSize(12.5f);
                tb.setTypeface(Typeface.DEFAULT_BOLD);
                tb.setAllCaps(false);
                tb.setPadding((int) (6 * dp), (int) (8 * dp), (int) (6 * dp), (int) (8 * dp));
                tb.setMinimumHeight((int) (40 * dp));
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

        // --- Mode 0: Cloud Multi-thread Panel ---
        panelCloud = makeSubPanel(dp);
        tvThreadInfo = new TextView(this);
        tvThreadInfo.setTextColor(Color.parseColor("#C5D1E8"));
        tvThreadInfo.setTextSize(12f);
        panelCloud.addView(tvThreadInfo);

        LinearLayout thRow = new LinearLayout(this);
        thRow.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < threadChoices.length; i++) {
            final int tVal = threadChoices[i];
            Button b = new Button(this);
            b.setText(tVal + " 线程");
            b.setTextSize(12f);
            b.setAllCaps(false);
            b.setMinimumHeight((int) (34 * dp));
            b.setPadding((int) (4 * dp), (int) (4 * dp), (int) (4 * dp), (int) (4 * dp));
            b.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    dlThreads = tVal;
                    prefs.edit().putInt(PREF_THREADS, dlThreads).apply();
                    updateThreadButtons();
                }
            });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
            if (i < threadChoices.length - 1) lp.rightMargin = (int) (6 * dp);
            thRow.addView(b, lp);
            threadBtns[i] = b;
        }
        panelCloud.addView(thRow, marginLp(dp, 8, 2));
        card.addView(panelCloud, marginLp(dp, 2, 10));

        // --- Mode 1: Quark / Baidu Netdisk Panel ---
        panelPan = makeSubPanel(dp);
        tvPanHint = new TextView(this);
        tvPanHint.setText("通过夸克网盘 / 百度网盘满速下载完整资源压缩包（约 9.1 GB）到手机后，点下方「扫描网盘下载目录并导入」即可免外网安装，后续小补丁仍支持云端增量更新。");
        tvPanHint.setTextColor(Color.parseColor("#C5D1E8"));
        tvPanHint.setTextSize(12f);
        tvPanHint.setLineSpacing(2 * dp, 1.0f);
        panelPan.addView(tvPanHint);

        LinearLayout panBtnRow = new LinearLayout(this);
        panBtnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnOpenQuark = makeBtn("打开夸克网盘下载", "#2F66D0", "#FFFFFF", dp);
        btnOpenQuark.setTextSize(12.5f);
        btnOpenQuark.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openExternalPan(panQuarkUrl, "夸克网盘"); }
        });
        btnOpenBaidu = makeBtn("打开百度网盘下载", "#2579C7", "#FFFFFF", dp);
        btnOpenBaidu.setTextSize(12.5f);
        btnOpenBaidu.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openExternalPan(panBaiduUrl, "百度网盘"); }
        });
        LinearLayout.LayoutParams lpP1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        lpP1.rightMargin = (int) (6 * dp);
        panBtnRow.addView(btnOpenQuark, lpP1);
        panBtnRow.addView(btnOpenBaidu, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f));
        panelPan.addView(panBtnRow, marginLp(dp, 8, 6));

        btnPanScan = makeBtn("手动选择网盘已下好的 ZIP 压缩包导入", "#34425E", "#EEF2FF", dp);
        btnPanScan.setTextSize(12.5f);
        btnPanScan.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!working) pickLocalZipFile(); }
        });
        panelPan.addView(btnPanScan, marginLp(dp, 0, 2));
        card.addView(panelPan, marginLp(dp, 2, 10));

        // --- Mode 2: Local Scan & Import Panel ---
        panelLocal = makeSubPanel(dp);
        TextView tvLocalDesc = new TextView(this);
        tvLocalDesc.setText("自动扫描手机 Download、夸克下载、百度网盘及下方自定义目录中的完整资源包或 7 个分包 ZIP（支持单整合包直接解压，也支持缺包自动云端补全）：");
        tvLocalDesc.setTextColor(Color.parseColor("#C5D1E8"));
        tvLocalDesc.setTextSize(12f);
        panelLocal.addView(tvLocalDesc);

        etLocalDir = makeEditText(dp,
                prefs.getString(PREF_LOCAL_DIR, new File(getFallbackDownloadDir().getAbsolutePath()).getAbsolutePath()),
                "本地资源目录路径（默认 Download/DestinyChildMod）");
        panelLocal.addView(etLocalDir, marginLp(dp, 8, 6));

        LinearLayout locRow = new LinearLayout(this);
        locRow.setOrientation(LinearLayout.HORIZONTAL);
        Button btnScanNow = makeBtn("扫描目录", "#354463", "#EEF2FF", dp);
        btnScanNow.setTextSize(12.5f);
        btnScanNow.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { scanLocalSourcesUi(); }
        });
        Button btnPickZip = makeBtn("选择单个 ZIP 包", "#354463", "#EEF2FF", dp);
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
        tvLocalScanResult.setText("点击「扫描目录」检测本地已下载的资源包");
        tvLocalScanResult.setTextColor(Color.parseColor("#98A7C2"));
        tvLocalScanResult.setTextSize(11.5f);
        panelLocal.addView(tvLocalScanResult);
        card.addView(panelLocal, marginLp(dp, 2, 10));

        // --- Mode 3: LAN / Custom Mirror Panel ---
        panelLan = makeSubPanel(dp);
        TextView tvLanDesc = new TextView(this);
        tvLanDesc.setText("填写电脑局域网资源站地址（如 http://192.168.5.10:8899）或自建国内高速镜像（如魔搭/对象存储根地址），将优先从该地址 12 线程并发拉取，失败自动回退 R2：");
        tvLanDesc.setTextColor(Color.parseColor("#C5D1E8"));
        tvLanDesc.setTextSize(12f);
        panelLan.addView(tvLanDesc);

        etCustomBase = makeEditText(dp, prefs.getString(PREF_CUSTOM_BASE, ""), "例如：http://192.168.1.100:8899");
        etCustomBase.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        panelLan.addView(etCustomBase, marginLp(dp, 8, 6));

        Button btnResetBase = makeBtn("恢复默认官方 R2 地址", "#354463", "#D8E2F4", dp);
        btnResetBase.setTextSize(12f);
        btnResetBase.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                etCustomBase.setText(DEFAULT_R2_BASE);
                prefs.edit().putString(PREF_CUSTOM_BASE, "").apply();
                toast("已恢复默认 R2 地址");
            }
        });
        panelLan.addView(btnResetBase, marginLp(dp, 0, 2));
        card.addView(panelLan, marginLp(dp, 2, 10));

        // Progress Bar + Status
        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setMax(1000);
        progressBar.setProgress(0);
        card.addView(progressBar, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, (int) (12 * dp)));

        statusTv = new TextView(this);
        statusTv.setText("准备就绪");
        statusTv.setTextColor(Color.parseColor("#F1F5FF"));
        statusTv.setTextSize(13.8f);
        statusTv.setTypeface(Typeface.DEFAULT_BOLD);
        statusTv.setGravity(Gravity.CENTER);
        card.addView(statusTv, marginLp(dp, 6, 2));

        detailTv = new TextView(this);
        detailTv.setText("");
        detailTv.setTextColor(Color.parseColor("#92A1BC"));
        detailTv.setTextSize(11.8f);
        detailTv.setGravity(Gravity.CENTER);
        card.addView(detailTv, marginLp(dp, 0, 10));

        // Primary Action + Cancel + Launch
        btnPrimaryAction = makeBtn("开始下载并安装全部游戏资源（12线程加速）", "#F5C451", "#181208", dp);
        btnPrimaryAction.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                if (!working) handlePrimaryAction();
            }
        });
        card.addView(btnPrimaryAction, marginLp(dp, 0, 8));

        btnCancel = makeBtn("暂停 / 取消当前任务（支持断点续传）", "#6E2E36", "#FFE8EC", dp);
        btnCancel.setVisibility(View.GONE);
        btnCancel.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                cancelled = true;
                appendLog("[INFO] 已请求暂停，当前已完成分片将自动保留...");
            }
        });
        card.addView(btnCancel, marginLp(dp, 0, 8));

        btnLaunch = makeBtn("启动《天命之子》", "#26965D", "#FFFFFF", dp);
        btnLaunch.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { launchGame(); }
        });
        card.addView(btnLaunch, marginLp(dp, 0, 10));

        // Collapsible Optional Advanced & Write Modes Panel
        btnToggleAdvanced = makeBtn("⚙️ 可选高级写入方式（无线调试 / SAF / 文件工具） ▾", "#1D2436", "#B7C5DF", dp);
        btnToggleAdvanced.setTextSize(12.2f);
        btnToggleAdvanced.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                boolean show = panelAdvanced.getVisibility() != View.VISIBLE;
                panelAdvanced.setVisibility(show ? View.VISIBLE : View.GONE);
                btnToggleAdvanced.setText(show
                        ? "⚙️ 收起可选高级写入方式 ▴"
                        : "⚙️ 可选高级写入方式（无线调试 / SAF / 文件工具） ▾");
            }
        });
        card.addView(btnToggleAdvanced, marginLp(dp, 2, 6));

        panelAdvanced = makeSubPanel(dp);
        panelAdvanced.setVisibility(View.GONE);

        tvAdvWriteHint = new TextView(this);
        tvAdvWriteHint.setTextColor(Color.parseColor("#B6C4DE"));
        tvAdvWriteHint.setTextSize(11.6f);
        tvAdvWriteHint.setLineSpacing(2 * dp, 1.0f);
        panelAdvanced.addView(tvAdvWriteHint, marginLp(dp, 0, 8));

        btnSafGrant = makeBtn("🔓 可选：授权 Android/data 目录直写（Android 11~13）", "#2D4C7C", "#FFFFFF", dp);
        btnSafGrant.setTextSize(12.2f);
        btnSafGrant.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { requestSafGameDir(); }
        });
        panelAdvanced.addView(btnSafGrant, marginLp(dp, 0, 6));

        Button btnWirelessDbg = makeBtn("⚡ 可选：前往系统「开发者选项 / 无线调试」（Android 11~16）", "#2B3C5E", "#E6EEFF", dp);
        btnWirelessDbg.setTextSize(12.2f);
        btnWirelessDbg.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openDeveloperWirelessSettings(); }
        });
        panelAdvanced.addView(btnWirelessDbg, marginLp(dp, 0, 6));

        Button btnCopyShell = makeBtn("📋 复制一键解压写入命令（供 Shizuku/无线ADB/电脑终端执行）", "#2B3C5E", "#E6EEFF", dp);
        btnCopyShell.setTextSize(12f);
        btnCopyShell.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { copyAdbExtractCommand(); }
        });
        panelAdvanced.addView(btnCopyShell, marginLp(dp, 0, 6));

        LinearLayout extAppsRow = new LinearLayout(this);
        extAppsRow.setOrientation(LinearLayout.HORIZONTAL);
        Button btnOpenMt = makeBtn("打开 MT/ZA 解压", "#2A3348", "#D7E3F8", dp);
        btnOpenMt.setTextSize(12f);
        btnOpenMt.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openFileManagerHelper(); }
        });
        Button btnWriteCfg = makeBtn("仅修复 config.txt", "#2A3348", "#D7E3F8", dp);
        btnWriteCfg.setTextSize(12f);
        btnWriteCfg.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { writeConfigTxtAction(); }
        });
        LinearLayout.LayoutParams lpA1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        lpA1.rightMargin = (int) (6 * dp);
        extAppsRow.addView(btnOpenMt, lpA1);
        extAppsRow.addView(btnWriteCfg, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f));
        panelAdvanced.addView(extAppsRow, marginLp(dp, 0, 2));

        card.addView(panelAdvanced, marginLp(dp, 0, 10));

        // Log area
        logTv = new TextView(this);
        logTv.setTextColor(Color.parseColor("#7D8BA5"));
        logTv.setTextSize(10.8f);
        logTv.setTypeface(Typeface.MONOSPACE);
        logTv.setPadding((int) (10 * dp), (int) (8 * dp), (int) (10 * dp), (int) (8 * dp));
        logTv.setBackground(roundRect("#0A0D15", "#1C2438", 8 * dp, 1));
        logTv.setText("[Ready] 天命之子安装器 v2.0 已就绪\n");
        card.addView(logTv, marginLp(dp, 2, 0));

        root.addView(card, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        sv.addView(root);
        setContentView(sv);

        updateThreadButtons();
        selectMode(MODE_CLOUD);
    }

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
        et.setTextSize(12.5f);
        et.setSingleLine(true);
        et.setPadding((int) (10 * dp), (int) (8 * dp), (int) (10 * dp), (int) (8 * dp));
        et.setBackground(roundRect("#0A0E17", "#344260", 8 * dp, 1));
        return et;
    }

    private GradientDrawable roundRect(String fillHex, String strokeHex, float radiusPx, int strokePx) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(Color.parseColor(fillHex));
        d.setCornerRadius(radiusPx);
        if (strokeHex != null && strokePx > 0) {
            d.setStroke(strokePx, Color.parseColor(strokeHex));
        }
        return d;
    }

    private Button makeBtn(String label, String bgHex, String fgHex, float dp) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextColor(Color.parseColor(fgHex));
        b.setTextSize(13.5f);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setAllCaps(false);
        b.setMinimumHeight((int) (44 * dp));
        b.setPadding((int) (12 * dp), (int) (9 * dp), (int) (12 * dp), (int) (9 * dp));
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

        if (mode == MODE_LOCAL) {
            scanLocalSourcesUi();
        }
        updatePrimaryActionLabel();
    }

    private void updateThreadButtons() {
        float dp = getResources().getDisplayMetrics().density;
        for (int i = 0; i < threadChoices.length; i++) {
            boolean sel = (threadChoices[i] == dlThreads);
            threadBtns[i].setBackground(roundRect(
                    sel ? "#F5C451" : "#182033",
                    sel ? "#F5C451" : "#303D5A",
                    7 * dp, 1
            ));
            threadBtns[i].setTextColor(Color.parseColor(sel ? "#181208" : "#C4D0E8"));
        }
        tvThreadInfo.setText("并发线程数（默认 12 线程，直连 Cloudflare R2 提速 5~6 倍；支持 4MB 分片断点续传与多源自动兜底）：");
        updatePrimaryActionLabel();
    }

    private void updatePrimaryActionLabel() {
        if (currentMode == MODE_CLOUD) {
            btnPrimaryAction.setText("步骤 2：一键云端高速下载并安装（" + dlThreads + " 线程并发）");
        } else if (currentMode == MODE_PAN) {
            btnPrimaryAction.setText("步骤 2：自动扫描网盘下载目录并安装资源");
        } else if (currentMode == MODE_LOCAL) {
            btnPrimaryAction.setText("步骤 2：扫描本地目录并导入安装（缺包可云端补齐）");
        } else {
            btnPrimaryAction.setText("步骤 2：从局域网 / 自定义高速镜像拉取安装");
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
                        @Override
                        public void run() {
                            if (!panQuarkUrl.isEmpty() || !panBaiduUrl.isEmpty()) {
                                tvPanHint.setText("✅ 已从云端同步最新网盘分享地址！点击下方按钮满速下载完整包到手机后，直接点金色按钮一键扫描导入即可。");
                            }
                        }
                    });
                } catch (Exception ignored) {
                }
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
            try { startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)); } catch (Exception ignored) {}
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

    private boolean hasWorkingSafWrite() {
        if (safTreeUri == null) return false;
        try {
            return new SafExtractor(getContentResolver(), safTreeUri).probeWrite();
        } catch (Exception e) {
            return false;
        }
    }

    private void requestSafGameDir() {
        try {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                    | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                    | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                    | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
            if (Build.VERSION.SDK_INT >= 26) {
                Uri initial = Uri.parse("content://com.android.externalstorage.documents/document/primary%3AAndroid%2Fdata%2F" + GAME_PKG + "%2Ffiles");
                intent.putExtra(DocumentsContract.EXTRA_INITIAL_URI, initial);
            }
            startActivityForResult(intent, REQ_SAF_GAME_DIR);
        } catch (Exception e) {
            toast("当前系统不支持目录授权（Android 14+ 系统已禁止第三方 SAF 访问 Android/data），可改用无线调试/电脑脚本。");
        }
    }

    private void openDeveloperWirelessSettings() {
        try {
            startActivity(new Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS));
            toast("请打开「无线调试」，或连接电脑后开启「USB 调试」");
        } catch (Exception e) {
            try {
                startActivity(new Intent(Settings.ACTION_DEVICE_INFO_SETTINGS));
                toast("请先连续点击「版本号」7 次开启开发者选项");
            } catch (Exception ignored) {
                toast("请前往系统设置手动打开开发者选项");
            }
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
            toast("已复制一键解压写入命令！可粘贴到 Shizuku 终端或电脑 adb shell 执行");
            appendLog("[CMD] 已复制一键解压命令到剪贴板");
        }
    }

    private void openFileManagerHelper() {
        for (String pkg : new String[]{"bin.mt.plus", "ru.zdevs.zarchiver"}) {
            Intent i = getPackageManager().getLaunchIntentForPackage(pkg);
            if (i != null) {
                startActivity(i);
                toast("请将 Download/DestinyChildMod 内的 ZIP 解压至 Android/data/" + GAME_PKG + "/files/");
                return;
            }
        }
        try {
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(Uri.fromFile(getFallbackDownloadDir()), "resource/folder");
            startActivity(i);
        } catch (Exception e) {
            toast("未检测到 MT 管理器 / ZArchiver，请手动打开系统文件管理查看 Download/DestinyChildMod/");
        }
    }

    private void openExternalPan(String url, String name) {
        if (url == null || url.isEmpty()) {
            toast("管理员尚未在云端配置" + name + "分享链接；若已自行从网盘下载，请直接点下方按钮导入！");
            return;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception e) {
            toast("无法打开链接：" + e.getMessage());
        }
    }

    private void pickLocalZipFile() {
        try {
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("application/zip");
            startActivityForResult(i, REQ_PICK_LOCAL_ZIP);
        } catch (Exception e) {
            try {
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.setType("*/*");
                startActivityForResult(i, REQ_PICK_LOCAL_ZIP);
            } catch (Exception ex) {
                toast("无法打开文件选择器：" + ex.getMessage());
            }
        }
    }

    private void writeConfigTxtAction() {
        if (canWriteDirectlyToGameDir()) {
            writeConfigTxt(getGameFilesDir(), DEFAULT_SERVER_ADDR);
            toast("已直写 config.txt -> " + DEFAULT_SERVER_ADDR);
            appendLog("[CFG] 已直写游戏目录 config.txt");
        } else if (hasWorkingSafWrite()) {
            try {
                String content = "{\n\"server_addr\":\"" + DEFAULT_SERVER_ADDR + "\",\n\"patch_addr\":\"" + DEFAULT_PATCH_HOST + "\"\n}\n";
                new SafExtractor(getContentResolver(), safTreeUri).writeTextFile("config.txt", content);
                toast("已通过 SAF 写入 config.txt");
            } catch (Exception e) {
                toast("SAF 写入失败：" + e.getMessage());
            }
        } else {
            File dir = getFallbackDownloadDir();
            dir.mkdirs();
            writeConfigTxt(dir, DEFAULT_SERVER_ADDR);
            toast("受系统限制，已生成到 Download/DestinyChildMod/config.txt");
        }
    }

    private void refreshState() {
        boolean gameOk = isGameInstalled();
        boolean permOk = hasAllFilesAccess();
        boolean directOk = canWriteDirectlyToGameDir();
        boolean safOk = !directOk && hasWorkingSafWrite();
        boolean hasPack = new File(getGameFilesDir(), "pack.pck").exists();

        StringBuilder sb = new StringBuilder();
        sb.append("• 系统环境：Android ").append(Build.VERSION.RELEASE).append(" (API ").append(Build.VERSION.SDK_INT).append(")\n");
        sb.append("• 游戏本体 (2.9.5)：").append(gameOk ? "✅ 已安装" : "⬜ 待安装（已内置 50.4MB 离线包）").append('\n');
        sb.append("• 文件权限：").append(permOk ? "✅ 已授予" : "⚠️ 建议先点下方按钮授权").append('\n');
        if (directOk) {
            sb.append("• 写入模式：✅ 原生直写游戏目录（100% 全自动解压直进）\n");
        } else if (safOk) {
            sb.append("• 写入模式：✅ SAF 授权直写游戏目录（全自动解压直进）\n");
        } else {
            sb.append("• 写入模式：📦 保存至 Download/DestinyChildMod（Android ").append(Build.VERSION.RELEASE)
                    .append(" 限制跨应用直写 Android/data，可在下方可选高级项开启直写或用电脑/解压工具同步）\n");
        }
        sb.append("• 本地核心包：").append(hasPack ? "✅ 已检测到 pack.pck" : "⬜ 待写入完整资源");

        envBadge.setText(sb.toString());
        btnPerm.setVisibility((!directOk && !permOk) ? View.VISIBLE : View.GONE);
        btnInstallGame.setVisibility(gameOk ? View.GONE : View.VISIBLE);
        btnLaunch.setVisibility(gameOk ? View.VISIBLE : View.GONE);

        btnSafGrant.setVisibility((!directOk && Build.VERSION.SDK_INT >= 30 && Build.VERSION.SDK_INT <= 33) ? View.VISIBLE : View.GONE);
        tvAdvWriteHint.setText(directOk
                ? "当前设备已支持原生直写 Android/data，无需任何额外设置即可全自动安装。"
                : "Android 11~16 系统默认隔离其他软件的 Android/data 目录。以下方式均为【完全可选】：\n"
                + "• Android 11~13：可点下方 SAF 授权实现全自动直写；\n"
                + "• Android 14~16：可通过无线调试 / Shizuku 终端粘贴一键命令，或手机插电脑运行一键脚本直推。");
    }

    private void handlePrimaryAction() {
        if (currentMode == MODE_CLOUD) {
            startCloudOrLanDownload(null);
        } else if (currentMode == MODE_LAN) {
            String custom = etCustomBase.getText().toString().trim();
            while (custom.endsWith("/")) custom = custom.substring(0, custom.length() - 1);
            prefs.edit().putString(PREF_CUSTOM_BASE, custom).apply();
            if (custom.isEmpty()) {
                toast("请先输入局域网或自定义镜像地址（如 http://192.168.1.100:8899）");
                return;
            }
            startCloudOrLanDownload(custom);
        } else if (currentMode == MODE_PAN || currentMode == MODE_LOCAL) {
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
        if (f != null && f.isDirectory()) {
            String k = f.getAbsolutePath();
            if (seen.add(k)) list.add(f);
        }
    }

    private Map<String, File> scanLocalZips() {
        Map<String, File> found = new LinkedHashMap<>();
        for (File d : collectCandidateSearchDirs()) {
            File[] files = d.listFiles();
            if (files == null) continue;
            Arrays.sort(files);
            for (File f : files) {
                if (!f.isFile()) continue;
                String name = f.getName();
                String low = name.toLowerCase(Locale.US);
                if (!low.endsWith(".zip")) continue;
                if (low.startsWith(".tmp_")) continue;
                if (low.startsWith("dc_base_") || low.startsWith("dc_mod_patch_")
                        || low.contains("天命之子") || low.contains("destiny-child") || low.contains("destinychild")) {
                    if (!found.containsKey(name) || f.length() > found.get(name).length()) {
                        found.put(name, f);
                    }
                }
            }
        }
        return found;
    }

    private void scanLocalSourcesUi() {
        Map<String, File> found = scanLocalZips();
        if (found.isEmpty()) {
            tvLocalScanResult.setText("暂未在常见目录（Download / 夸克 / 百度网盘）发现资源 ZIP；你也可以点上方「选择单个 ZIP 包」手动指定。");
            return;
        }
        long tot = 0L;
        StringBuilder sb = new StringBuilder();
        sb.append("✅ 发现 ").append(found.size()).append(" 个本地资源压缩包：\n");
        for (File f : found.values()) {
            tot += f.length();
            sb.append("  • ").append(f.getName())
                    .append(String.format(Locale.US, " (%.1f MB)\n", f.length() / 1048576.0));
        }
        sb.append(String.format(Locale.US, "合计 %.2f GB，点击下方金色按钮即可一键导入安装！", tot / 1073741824.0));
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
                        setUi("正在释放内置游戏本体...", "离线释放中（50.4 MB），无需等待下载", -1);
                        appendLog("[APK] 释放内置纯净 destiny-child-2.9.5.apk...");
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
                    } catch (Exception ignored) {
                        appendLog("[APK] 回退从 R2 多线程下载游戏本体...");
                    }

                    if (!extractedFromAssets) {
                        ParallelDownloader.download(
                                Collections.singletonList(GAME_APK_URL),
                                apkFile, 0, "", dlThreads,
                                makeDlListener(1, 1, "destiny-child-2.9.5.apk", 0, 52800000L)
                        );
                    }
                    if (cancelled) return;
                    appendLog("[APK] 呼起系统安装界面...");
                    setUi("请在系统弹窗中点击「安装」游戏本体", "安装完成后返回本应用，执行步骤 2", 1000);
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
                    boolean safOk = !directOk && hasWorkingSafWrite();
                    SafExtractor saf = safOk ? new SafExtractor(getContentResolver(), safTreeUri) : null;

                    File targetDir = directOk ? getGameFilesDir() : getFallbackDownloadDir();
                    if (!targetDir.exists()) targetDir.mkdirs();

                    setUi("正在获取资源清单...", customBase != null ? customBase : "连接云端服务器", -1);
                    JSONObject manifest = fetchManifest(customBase);
                    String serverAddr = manifest.optString("server_addr", DEFAULT_SERVER_ADDR);
                    JSONArray parts = manifest.optJSONArray("parts");
                    if (parts == null || parts.length() == 0) {
                        throw new IOException("资源清单为空，请检查网络或镜像地址");
                    }

                    // Also scan local folders so any already-downloaded parts (e.g. from Netdisk) are reused automatically!
                    Map<String, File> localCache = scanLocalZips();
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
                            if (!directOk && !safOk && !new File(targetDir, p.getString("filename")).exists()) {
                                // zip removed in fallback folder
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
                        writeConfigAllModes(directOk, saf, targetDir, serverAddr);
                        setUi("✅ 全部资源已是最新版本！",
                                (directOk || safOk) ? "点击绿色按钮「启动《天命之子》」即可开玩" : "全部分包已在 Download/DestinyChildMod",
                                1000);
                        appendLog("[OK] 全部资源分包已校验最新。");
                        return;
                    }

                    long freeBytes = targetDir.getUsableSpace();
                    long maxPart = 0L;
                    for (JSONObject p : todo) maxPart = Math.max(maxPart, p.optLong("size", 0L));
                    long minNeed = (directOk || safOk)
                            ? Math.max(maxPart + 512L * 1024L * 1024L, totalTodo + 300L * 1024L * 1024L)
                            : totalTodo + 300L * 1024L * 1024L;
                    if (freeBytes > 0 && freeBytes < minNeed) {
                        throw new IOException(String.format(Locale.US,
                                "剩余存储空间不足：当前 %.2f GB，预计至少需 %.2f GB",
                                freeBytes / 1073741824.0, minNeed / 1073741824.0));
                    }

                    appendLog(String.format(Locale.US, "[Plan] 待处理 %d/%d 分包 (%.1f MB) · %d 线程 · %s",
                            todo.size(), parts.length(), totalTodo / 1048576.0, dlThreads,
                            directOk ? "原生直写" : (safOk ? "SAF直写" : "保存至Download")));

                    long doneBefore = 0L;
                    for (int idx = 0; idx < todo.size(); idx++) {
                        if (cancelled) return;
                        JSONObject p = todo.get(idx);
                        String pid = p.getString("id");
                        String fn = p.getString("filename");
                        long sz = p.optLong("size", 0L);
                        String sha = p.optString("sha256", "");

                        List<String> urls = buildPartUrls(p, customBase);
                        File zipFile = (directOk || safOk) ? new File(getDownloadTempDir(targetDir), ".tmp_" + fn) : new File(targetDir, fn);

                        // Reuse verified local file if user already downloaded it via Netdisk!
                        boolean reusedLocal = false;
                        File pre = localCache.get(fn);
                        if (pre != null && pre.isFile() && (sz <= 0 || pre.length() == sz)) {
                            setUi(String.format(Locale.US, "复用本地分包 %d/%d (%s)...", idx + 1, todo.size(), fn),
                                    "正在校验本地已有压缩包 SHA-256...", -1);
                            if (ParallelDownloader.verifySha256(pre, sha, makeDlListener(idx + 1, todo.size(), fn, doneBefore, totalTodo))) {
                                zipFile = pre;
                                reusedLocal = true;
                                appendLog(String.format(Locale.US, "[%d/%d] 免下载复用本地包: %s", idx + 1, todo.size(), pre.getAbsolutePath()));
                            }
                        }

                        if (!reusedLocal) {
                            appendLog(String.format(Locale.US, "[%d/%d] %d线程下载 %s (%.1f MB)...",
                                    idx + 1, todo.size(), dlThreads, fn, sz / 1048576.0));
                            ParallelDownloader.download(
                                    urls, zipFile, sz, sha, dlThreads,
                                    makeDlListener(idx + 1, todo.size(), fn, doneBefore, totalTodo)
                            );
                            if (cancelled) return;
                        }

                        if (directOk) {
                            setUi(String.format(Locale.US, "正在解压 %d/%d (%s)...", idx + 1, todo.size(), fn),
                                    "写入游戏目录中，请保持前台", -1);
                            int extracted = extractZipDirect(zipFile, targetDir, idx + 1, todo.size(), fn);
                            writeConfigTxt(targetDir, serverAddr);
                            if (!reusedLocal) zipFile.delete();
                            appendLog(String.format(Locale.US, "[%d/%d] 解压完成 (%d 文件)", idx + 1, todo.size(), extracted));
                        } else if (safOk && saf != null) {
                            setUi(String.format(Locale.US, "正在 SAF 直写解压 %d/%d (%s)...", idx + 1, todo.size(), fn),
                                    "直写 Android/data 中，请保持前台", -1);
                            final int pNum = idx + 1, pTot = todo.size();
                            int extracted = saf.extractZip(zipFile, new SafExtractor.Callback() {
                                @Override public void onFileExtracted(int count) {
                                    setUi(String.format(Locale.US, "SAF 直写解压 %d/%d (%s)...", pNum, pTot, fn),
                                            "已直写 " + count + " 个文件...", -1);
                                }
                                @Override public boolean isCancelled() { return cancelled; }
                            });
                            writeConfigAllModes(false, saf, targetDir, serverAddr);
                            if (!reusedLocal) zipFile.delete();
                            appendLog(String.format(Locale.US, "[%d/%d] SAF 直写完成 (%d 文件)", idx + 1, todo.size(), extracted));
                        } else {
                            appendLog(String.format(Locale.US, "[%d/%d] 校验通过 -> %s", idx + 1, todo.size(), zipFile.getAbsolutePath()));
                        }

                        installed.put(pid, sha);
                        saveState(targetDir, installed);
                        doneBefore += Math.max(1L, sz);
                    }

                    writeConfigAllModes(directOk, saf, targetDir, serverAddr);
                    if (directOk || safOk) {
                        setUi("✅ 全部资源安装完成！", "点击下方绿色按钮「启动《天命之子》」立即开玩", 1000);
                        appendLog("[DONE] 全部就绪！");
                    } else {
                        setUi("✅ 全部资源下载并校验完成！",
                                "已保存至 Download/DestinyChildMod；点下方「可选高级写入方式」复制一键写入命令或解压到游戏目录",
                                1000);
                        appendLog("[DONE] 全部校验完成 -> Download/DestinyChildMod");
                    }
                } catch (Exception e) {
                    if (cancelled) {
                        setUi("已暂停下载", "已保存分片进度，下次点击可断点续传", 0);
                    } else {
                        setUi("任务中断（已保留断点进度）", String.valueOf(e.getMessage()), 0);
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
                    Map<String, File> found = scanLocalZips();
                    if (found.isEmpty()) {
                        throw new IOException("未在 Download / 夸克 / 百度网盘目录找到资源 ZIP。请先下载完成后重试，或点击「选择单个 ZIP 包」手动指定。");
                    }

                    boolean directOk = canWriteDirectlyToGameDir();
                    boolean safOk = !directOk && hasWorkingSafWrite();
                    SafExtractor saf = safOk ? new SafExtractor(getContentResolver(), safTreeUri) : null;
                    File targetDir = directOk ? getGameFilesDir() : getFallbackDownloadDir();
                    if (!targetDir.exists()) targetDir.mkdirs();

                    List<File> zips = new ArrayList<>(found.values());
                    appendLog("[Local] 扫描到 " + zips.size() + " 个本地资源压缩包，开始处理...");

                    if (!directOk && !safOk) {
                        // In Android 14-16 fallback mode, ensure files are in or referenced cleanly, write config.txt
                        writeConfigTxt(targetDir, DEFAULT_SERVER_ADDR);
                        StringBuilder names = new StringBuilder();
                        for (File z : zips) {
                            names.append(z.getName()).append(" ");
                            appendLog("[Local] 已识别: " + z.getAbsolutePath());
                        }
                        setUi("✅ 已检测到 " + zips.size() + " 个本地资源包！",
                                "因 Android " + Build.VERSION.RELEASE + " 限制直写 Android/data，请展开下方「可选高级写入方式」用无线调试命令 / MT 管理器 / 电脑脚本写入游戏目录",
                                1000);
                        return;
                    }

                    for (int i = 0; i < zips.size(); i++) {
                        if (cancelled) return;
                        File z = zips.get(i);
                        final String fn = z.getName();
                        final int curIdx = i + 1, tot = zips.size();
                        appendLog(String.format(Locale.US, "[Local %d/%d] 正在解压 %s (%.1f MB)...",
                                curIdx, tot, fn, z.length() / 1048576.0));
                        setUi(String.format(Locale.US, "正在本地解压 %d/%d (%s)...", curIdx, tot, fn),
                                "高速离线解压中，无需消耗流量", (i * 1000) / Math.max(1, tot));
                        int cnt;
                        if (directOk) {
                            cnt = extractZipDirect(z, targetDir, curIdx, tot, fn);
                        } else {
                            cnt = saf.extractZip(z, new SafExtractor.Callback() {
                                @Override public void onFileExtracted(int count) {
                                    setUi(String.format(Locale.US, "SAF 直写解压 %d/%d (%s)...", curIdx, tot, fn),
                                            "已写入 " + count + " 个文件...", -1);
                                }
                                @Override public boolean isCancelled() { return cancelled; }
                            });
                        }
                        appendLog(String.format(Locale.US, "[Local %d/%d] 解压完成 (%d 文件)", curIdx, tot, cnt));
                    }

                    writeConfigAllModes(directOk, saf, targetDir, DEFAULT_SERVER_ADDR);
                    setUi("✅ 本地资源导入完成！", "已写入服务器配置，点击下方绿色按钮即可启动《天命之子》", 1000);
                    appendLog("[DONE] 本地离线导入全部完成！");
                } catch (Exception e) {
                    setUi("本地导入提示", String.valueOf(e.getMessage()), 0);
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
                    boolean safOk = !directOk && hasWorkingSafWrite();
                    SafExtractor saf = safOk ? new SafExtractor(getContentResolver(), safTreeUri) : null;
                    if (!directOk && !safOk) {
                        throw new IOException("当前 Android " + Build.VERSION.RELEASE + " 未开启直写权限，请先展开「可选高级写入方式」授权直写或使用无线调试/电脑脚本导入该 ZIP。");
                    }
                    File targetDir = directOk ? getGameFilesDir() : getFallbackDownloadDir();
                    if (!targetDir.exists()) targetDir.mkdirs();

                    setUi("正在解压所选 ZIP 资源包...", "离线直写中，请保持前台", -1);
                    appendLog("[Pick] 读取所选 ZIP: " + zipUri.getLastPathSegment());
                    if (directOk) {
                        try (InputStream is = getContentResolver().openInputStream(zipUri)) {
                            if (is == null) throw new IOException("无法读取所选文件");
                            int cnt = extractZipStreamDirect(is, targetDir, 1, 1, "所选压缩包");
                            appendLog("[Pick] 解压完成 (" + cnt + " 文件)");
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
                        int cnt = saf.extractZip(tmp, new SafExtractor.Callback() {
                            @Override public void onFileExtracted(int count) {
                                setUi("SAF 直写解压所选 ZIP...", "已写入 " + count + " 个文件...", -1);
                            }
                            @Override public boolean isCancelled() { return cancelled; }
                        });
                        tmp.delete();
                        appendLog("[Pick] SAF 直写完成 (" + cnt + " 文件)");
                    }
                    writeConfigAllModes(directOk, saf, targetDir, DEFAULT_SERVER_ADDR);
                    setUi("✅ 所选 ZIP 导入完成！", "点击下方绿色按钮启动游戏", 1000);
                } catch (Exception e) {
                    setUi("ZIP 导入提示", String.valueOf(e.getMessage()), 0);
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
        if (customBase != null && !customBase.isEmpty() && !fn.isEmpty()) {
            urls.add(customBase + "/" + fn);
        }
        JSONArray mirrors = part.optJSONArray("urls");
        if (mirrors != null) {
            for (int i = 0; i < mirrors.length(); i++) {
                String u = mirrors.optString(i, "").trim();
                if (!u.isEmpty() && !urls.contains(u)) urls.add(u);
            }
        }
        String primary = part.optString("url", "").trim();
        if (!primary.isEmpty() && !urls.contains(primary)) {
            urls.add(primary);
        }
        String r2Fallback = DEFAULT_R2_BASE + "/" + fn;
        if (!fn.isEmpty() && !urls.contains(r2Fallback)) {
            urls.add(r2Fallback);
        }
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
                    etaStr = String.format(Locale.US, " · 约剩 %d分%02d秒", etaSec / 60, etaSec % 60);
                }
                setUi(
                        String.format(Locale.US, "下载分包 %d/%d (%.1f%%) · %d线程", partNum, partTotal, pct, activeThreads),
                        String.format(Locale.US, "%s · %.1f / %.1f MB · %.2f MB/s%s",
                                fn, currentPartBytes / 1048576.0, partTotalBytes / 1048576.0, speedMBps, etaStr),
                        overall
                );
            }

            @Override
            public void onStatus(String title, String detail) {
                setUi(title, detail, -1);
            }

            @Override
            public boolean isCancelled() {
                return cancelled;
            }
        };
    }

    private void writeConfigAllModes(boolean directOk, SafExtractor saf, File fallbackDir, String serverAddr) {
        String addr = (serverAddr != null && !serverAddr.trim().isEmpty()) ? serverAddr.trim() : DEFAULT_SERVER_ADDR;
        String content = "{\n\"server_addr\":\"" + addr + "\",\n\"patch_addr\":\"" + DEFAULT_PATCH_HOST + "\"\n}\n";
        if (directOk) {
            writeConfigTxt(getGameFilesDir(), addr);
        } else if (saf != null) {
            try { saf.writeTextFile("config.txt", content); } catch (Exception ignored) {}
        } else if (fallbackDir != null) {
            writeConfigTxt(fallbackDir, addr);
        }
    }

    private void writeConfigTxt(File filesDir, String serverAddr) {
        try {
            if (!filesDir.exists()) filesDir.mkdirs();
            String addr = (serverAddr != null && !serverAddr.trim().isEmpty()) ? serverAddr.trim() : DEFAULT_SERVER_ADDR;
            String content = "{\n\"server_addr\":\"" + addr + "\",\n\"patch_addr\":\"" + DEFAULT_PATCH_HOST + "\"\n}\n";
            try (FileOutputStream fos = new FileOutputStream(new File(filesDir, "config.txt"))) {
                fos.write(content.getBytes(StandardCharsets.UTF_8));
            }
        } catch (Exception ignored) {
        }
    }

    private JSONObject fetchManifest(String customBase) throws Exception {
        List<String> candidates = new ArrayList<>();
        if (customBase != null && !customBase.isEmpty()) {
            candidates.add(customBase + "/manifest.json");
        }
        candidates.add(MANIFEST_PRIMARY);
        candidates.add(MANIFEST_FALLBACK);

        Exception lastErr = null;
        for (String u : candidates) {
            try {
                HttpURLConnection conn = ParallelDownloader.openConn(u, 0, -1);
                try {
                    int code = conn.getResponseCode();
                    if (code < 200 || code >= 300) throw new IOException("HTTP " + code);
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

    private int extractZipDirect(File zipFile, File destRoot, int partNum, int partTotal, String fn) throws IOException {
        try (InputStream is = new BufferedInputStream(new FileInputStream(zipFile), 131072)) {
            return extractZipStreamDirect(is, destRoot, partNum, partTotal, fn);
        }
    }

    private int extractZipStreamDirect(InputStream rawIs, File destRoot, int partNum, int partTotal, String fn) throws IOException {
        String rootCanon = destRoot.getCanonicalPath() + File.separator;
        byte[] buf = new byte[65536];
        int count = 0;
        long lastUi = 0;
        try (ZipInputStream zis = new ZipInputStream(rawIs)) {
            ZipEntry entry;
            while ((entry = zis.getNextEntry()) != null) {
                if (cancelled) return count;
                String name = entry.getName().replace('\\', '/');
                while (name.startsWith("/")) name = name.substring(1);
                // Strip leading "files/" wrapper if user imported an all-in-one archive with files/ prefix
                if (name.startsWith("files/")) name = name.substring(6);
                if (name.isEmpty() || name.contains("..")) {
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
                        setUi(String.format(Locale.US, "正在解压 %d/%d (%s)...", partNum, partTotal, fn),
                                String.format(Locale.US, "已写入 %d 个资源文件...", c), -1);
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
            if (i == null) {
                setUi("尚未安装游戏本体", "请先点击步骤 1 安装内置《天命之子》游戏本体", 0);
                return;
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            setUi("启动游戏失败", String.valueOf(e.getMessage()), 0);
        }
    }

    private void appendLog(final String line) {
        ui.post(new Runnable() {
            @Override
            public void run() {
                if (logBuf.length() > 3500) logBuf.delete(0, 1200);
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

    private void setWorkingUi(final boolean isWork) {
        ui.post(new Runnable() {
            @Override
            public void run() {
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
        } catch (Exception ignored) {
        }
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
        } catch (Exception ignored) {
        }
    }
}
