package com.dcmod.installer;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.RemoteInput;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;

/**
 * Handles inline 6-digit Wireless Debugging pairing code replies right from the
 * Android notification shade (Shizuku-style UX without needing any third-party app!).
 */
public class AdbPairReceiver extends BroadcastReceiver {
    public static final String ACTION_PAIR_REPLY = "com.dcmod.installer.ACTION_PAIR_REPLY";
    public static final String KEY_PAIR_CODE = "key_pair_code";
    public static final String ACTION_ADB_STATE_CHANGED = "com.dcmod.installer.ACTION_ADB_STATE_CHANGED";
    public static final String EXTRA_MSG = "msg";
    public static final String EXTRA_OK = "ok";

    public static final String CHANNEL_ID = "dc_wireless_adb";
    public static final int NOTIF_ID = 20261;
    private static final String GAME_PKG = "com.NextFloor.DestinyChild";

    public static void ensureChannel(Context ctx) {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null && nm.getNotificationChannel(CHANNEL_ID) == null) {
                NotificationChannel ch = new NotificationChannel(
                        CHANNEL_ID, "无线调试直写配对", NotificationManager.IMPORTANCE_HIGH);
                ch.setDescription("用于在系统「无线调试」页面直接输入 6 位配对码完成自动直写授权");
                nm.createNotificationChannel(ch);
            }
        }
    }

    public static void showPairingNotification(Context ctx, String title, String text, boolean withInput) {
        ensureChannel(ctx);
        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;

        Intent openApp = new Intent(ctx, InstallerActivity.class);
        openApp.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        int piFlags = Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE : PendingIntent.FLAG_UPDATE_CURRENT;
        PendingIntent contentPi = PendingIntent.getActivity(ctx, 1, openApp, piFlags);

        Notification.Builder nb = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(ctx, CHANNEL_ID)
                : new Notification.Builder(ctx);
        nb.setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(contentPi)
                .setOngoing(withInput)
                .setAutoCancel(!withInput);

        if (withInput && Build.VERSION.SDK_INT >= 24) {
            RemoteInput remoteInput = new RemoteInput.Builder(KEY_PAIR_CODE)
                    .setLabel("输入 6 位配对码（若未自动识别端口可填 端口:配对码）")
                    .build();
            Intent replyIntent = new Intent(ctx, AdbPairReceiver.class);
            replyIntent.setAction(ACTION_PAIR_REPLY);
            // RemoteInput PendingIntent MUST be MUTABLE on Android 12+!
            int replyFlags = Build.VERSION.SDK_INT >= 31
                    ? PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE
                    : PendingIntent.FLAG_UPDATE_CURRENT;
            PendingIntent replyPi = PendingIntent.getBroadcast(ctx, 2, replyIntent, replyFlags);
            Notification.Action action = new Notification.Action.Builder(
                    android.R.drawable.ic_menu_send, "输入 6 位配对码", replyPi)
                    .addRemoteInput(remoteInput)
                    .build();
            nb.addAction(action);
        }

        nm.notify(NOTIF_ID, nb.build());
    }

    @Override
    public void onReceive(final Context context, Intent intent) {
        if (intent == null || !ACTION_PAIR_REPLY.equals(intent.getAction())) return;
        Bundle remoteInput = RemoteInput.getResultsFromIntent(intent);
        if (remoteInput == null) return;
        final String raw = String.valueOf(remoteInput.getCharSequence(KEY_PAIR_CODE, "")).trim();
        if (raw.isEmpty()) return;

        final PendingResult pr = goAsync();
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    WirelessAdbHelper adb = WirelessAdbHelper.get(context);
                    int port = adb.getDiscoveredPairPort();
                    String host = adb.getDiscoveredPairHost();
                    String code = raw.replaceAll("\\s+", "");
                    if (code.contains(":")) {
                        String[] parts = code.split(":", 2);
                        port = Integer.parseInt(parts[0].trim());
                        code = parts[1].trim();
                    }
                    if (port <= 0) {
                        showPairingNotification(context,
                                "未自动检测到配对端口",
                                "请先点「使用配对码配对设备」停留在该弹窗，或直接回复「端口:6位码」（如 38921:123456）",
                                true);
                        notifyUi(context, false, "未自动发现配对端口，请回复 端口:配对码 或回安装器手动填写");
                        return;
                    }

                    showPairingNotification(context, "正在配对并连接无线调试...", "配对端口 " + port + "，请稍候 2 秒", false);
                    boolean paired = adb.pair(host, port, code);
                    if (!paired) {
                        showPairingNotification(context, "配对失败，请重试", "配对码错误或已过期，请重新点击「使用配对码配对设备」后再输入", true);
                        notifyUi(context, false, "无线调试配对失败（配对码错误或过期）");
                        return;
                    }

                    // Give adbd a short moment to publish connect service, then auto-connect!
                    try { Thread.sleep(800); } catch (InterruptedException ignored) {}
                    boolean connected = adb.connectAndVerify(adb.getDiscoveredConnHost(), adb.getDiscoveredConnPort(), GAME_PKG);
                    if (connected) {
                        showPairingNotification(context,
                                "✅ 无线调试直写已就绪！",
                                "Android " + Build.VERSION.RELEASE + " 已获得游戏目录直写权限！点击返回「天命之子安装器」即可一键全自动安装！",
                                false);
                        notifyUi(context, true, "✅ 无线调试配对并直写测试成功！现在可全自动解压进 Android/data！");
                    } else {
                        showPairingNotification(context,
                                "✅ 配对成功！请返回安装器点「自动连接」",
                                "已完成 6 位码配对，点击通知回到安装器点一次「连接无线调试」即可开始全自动直写。",
                                false);
                        notifyUi(context, false, "✅ 配对成功！请点下方「自动连接无线调试」完成连接");
                    }
                } catch (Exception e) {
                    showPairingNotification(context, "配对出错，请重试", String.valueOf(e.getMessage()), true);
                    notifyUi(context, false, "无线调试配对出错：" + e.getMessage());
                } finally {
                    pr.finish();
                }
            }
        }, "dc-adb-pair").start();
    }

    private void notifyUi(Context ctx, boolean ok, String msg) {
        Intent i = new Intent(ACTION_ADB_STATE_CHANGED);
        i.setPackage(ctx.getPackageName());
        i.putExtra(EXTRA_OK, ok);
        i.putExtra(EXTRA_MSG, msg);
        ctx.sendBroadcast(i);
    }
}
