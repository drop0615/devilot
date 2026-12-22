package io.github.drop0615.devilot.relay;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.bluetooth.BluetoothDevice;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.IBinder;

/**
 * HID を持ち続ける常駐 (フォアグラウンド) サービス。
 *
 * Android は、HID を登録したアプリが裏に回ると登録を外してしまう。
 * カメラなど別のアプリを前に出しても iPhone とつながったままにするため、ここで HidPeripheral を持つ。
 */
public class HidService extends Service implements HidPeripheral.Listener {

    private static final String CHANNEL = "relay";
    private static final int NOTIFICATION_ID = 1;
    static final String ACTION_STOP = "io.github.drop0615.devilot.relay.STOP";

    private static HidPeripheral peripheral;
    private static HidPeripheral.Listener uiListener;
    private static String lastStatus = "「開始」を押してください";
    private static BluetoothDevice lastHost;
    private static boolean lastConnected;

    /** 画面から使う。サービスが動いていなければ null。 */
    static HidPeripheral peripheral() { return peripheral; }

    /** 画面が出ている間だけ、状態の変化を画面にも流す。今の状態はすぐに 1 回流す。 */
    static void setUiListener(HidPeripheral.Listener l) {
        uiListener = l;
        if (l != null) {
            l.onStatus(lastStatus);
            l.onConnectionChanged(lastHost, lastConnected);
        }
    }

    static void start(Context c) {
        c.startForegroundService(new Intent(c, HidService.class));
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        // 命令が来るたびにここを通るので、つながっている間は「接続中」のまま出し直す
        startForeground(NOTIFICATION_ID, buildNotification(),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE);
        if (peripheral == null) {
            peripheral = new HidPeripheral(this, this);
            peripheral.start();
        } else if (intent != null && intent.getAction() != null) {
            runCommand(intent);
        }
        return START_NOT_STICKY;
    }

    /**
     * PC から adb で送る簡易コマンド (手順 2 の仮の道)。例:
     *   adb shell am start-foreground-service -n io.github.drop0615.devilot.relay/.HidService -a io.github.drop0615.devilot.relay.MOVE --ei dx 100 --ei dy 0
     * アクション: MOVE (dx, dy) / CORNER / CLICK / RCLICK / SCROLL (amount) / TYPE (text)
     *   / KEYBOARD (--ez on true|false … キーボードも名乗るか。既定はマウスのみ)
     */
    private void runCommand(Intent i) {
        String a = i.getAction();
        a = a.substring(a.lastIndexOf('.') + 1);
        switch (a) {
            case "MOVE":   peripheral.move(i.getIntExtra("dx", 0), i.getIntExtra("dy", 0)); break;
            case "CORNER": peripheral.move(-3000, -3000); break;
            case "CLICK":  peripheral.click(HidPeripheral.BUTTON_LEFT); break;
            case "RCLICK": peripheral.click(HidPeripheral.BUTTON_RIGHT); break;
            case "PRESS":   peripheral.press(HidPeripheral.BUTTON_LEFT); break;
            case "RELEASE": peripheral.release(HidPeripheral.BUTTON_LEFT); break;
            case "STEPS": { // 同じ移動を間をあけて何回も送る (速さを抑えて加速を避ける)
                int dx = i.getIntExtra("dx", 0), dy = i.getIntExtra("dy", 0);
                int n = i.getIntExtra("n", 1), ms = i.getIntExtra("ms", 15);
                new Thread(() -> {
                    for (int k = 0; k < n; k++) {
                        peripheral.move(dx, dy);
                        try { Thread.sleep(ms); } catch (InterruptedException e) { return; }
                    }
                }).start();
                break;
            }
            case "SCROLL": peripheral.scroll(i.getIntExtra("amount", 0)); break;
            case "KEYBOARD": peripheral.setKeyboard(i.getBooleanExtra("on", false)); break;
            case "KEY": // 修飾キー (1=Ctrl 2=Shift 4=Alt 8=Cmd) とキーコード 1 つ
                peripheral.tapKey(i.getIntExtra("mod", 0), i.getIntExtra("code", 0));
                break;
            case "TYPE": {
                String t = i.getStringExtra("text");
                if (t != null) peripheral.typeText(t);
                break;
            }
            default: onStatus("知らないコマンド: " + a); return;
        }
        onStatus("PC から: " + a);
    }

    @Override
    public void onDestroy() {
        if (peripheral != null) peripheral.stop();
        peripheral = null;
        onConnectionChanged(null, false);
        onStatus("停止しました");
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }

    // ---------------- HidPeripheral.Listener ----------------

    @Override
    public void onStatus(String message) {
        lastStatus = message;
        if (uiListener != null) uiListener.onStatus(message);
    }

    @Override
    public void onConnectionChanged(BluetoothDevice device, boolean connected) {
        lastHost = device;
        lastConnected = connected;
        if (uiListener != null) uiListener.onConnectionChanged(device, connected);
        if (peripheral != null) {
            getSystemService(NotificationManager.class).notify(NOTIFICATION_ID, buildNotification());
        }
    }

    // ---------------- 通知 ----------------

    /** 今の状態の文字。PC 側 (devilot.py) は、この「接続中」と「マウス + キーボード」を見て判断する。 */
    private String notificationText() {
        boolean keyboard = peripheral != null ? peripheral.hasKeyboard() : HidPeripheral.keyboardPref(this);
        return (lastConnected ? "接続中: " + HidPeripheral.name(lastHost) : "待機中")
                + " (" + (keyboard ? "マウス + キーボード" : "マウスのみ") + ")";
    }

    private Notification buildNotification() {
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel(
                CHANNEL, "中継", NotificationManager.IMPORTANCE_LOW));

        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stop = PendingIntent.getService(this, 1,
                new Intent(this, HidService.class).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE);

        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
                .setContentTitle("Devilot Relay")
                .setContentText(notificationText())
                .setContentIntent(open)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, "停止", stop).build())
                .build();
    }
}
