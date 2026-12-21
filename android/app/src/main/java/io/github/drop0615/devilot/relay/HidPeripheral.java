package io.github.drop0615.devilot.relay;

import android.annotation.SuppressLint;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothHidDevice;
import android.bluetooth.BluetoothHidDeviceAppSdpSettings;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import java.util.concurrent.Executor;
import java.util.concurrent.Executors;

/**
 * Android 端末を Bluetooth のマウス (と、必要ならキーボード) として見せる。
 *
 * レポート ID 1 = キーボード (修飾キー 1 byte, 予約 1 byte, キー 6 byte)  … キーボードをオンにしたときだけ
 * レポート ID 2 = マウス     (ボタン 1 byte, X, Y, ホイール 各 int8)
 *
 * 既定はマウスだけ。キーボードとして名乗ると、iPhone は「物理キーボードがある」と見て
 * 画面のキーボードを出さなくなるため。⌘L や文字入力を PC から送りたいときだけオンにする。
 *
 * マウスは相対移動しか送れない。1 回で動かせるのは -127..127。
 */
@SuppressLint("MissingPermission") // 権限は MainActivity で確認してから使う
public class HidPeripheral {

    public interface Listener {
        void onStatus(String message);
        void onConnectionChanged(BluetoothDevice device, boolean connected);
    }

    public static final byte ID_KEYBOARD = 1;
    public static final byte ID_MOUSE = 2;

    public static final int BUTTON_LEFT = 1;
    public static final int BUTTON_RIGHT = 2;
    public static final int BUTTON_MIDDLE = 4;

    private static final byte[] KEYBOARD_PART = {
            // ---- キーボード (Report ID 1) ----
            0x05, 0x01,             // Usage Page (Generic Desktop)
            0x09, 0x06,             // Usage (Keyboard)
            (byte) 0xA1, 0x01,      // Collection (Application)
            (byte) 0x85, ID_KEYBOARD, //   Report ID
            0x05, 0x07,             //   Usage Page (Key Codes)
            0x19, (byte) 0xE0,      //   Usage Minimum (224)
            0x29, (byte) 0xE7,      //   Usage Maximum (231)
            0x15, 0x00,             //   Logical Minimum (0)
            0x25, 0x01,             //   Logical Maximum (1)
            0x75, 0x01,             //   Report Size (1)
            (byte) 0x95, 0x08,      //   Report Count (8)
            (byte) 0x81, 0x02,      //   Input (Data, Variable, Absolute) 修飾キー
            (byte) 0x95, 0x01,      //   Report Count (1)
            0x75, 0x08,             //   Report Size (8)
            (byte) 0x81, 0x01,      //   Input (Constant) 予約
            (byte) 0x95, 0x06,      //   Report Count (6)
            0x75, 0x08,             //   Report Size (8)
            0x15, 0x00,             //   Logical Minimum (0)
            0x25, 0x65,             //   Logical Maximum (101)
            0x05, 0x07,             //   Usage Page (Key Codes)
            0x19, 0x00,             //   Usage Minimum (0)
            0x29, 0x65,             //   Usage Maximum (101)
            (byte) 0x81, 0x00,      //   Input (Data, Array) キー
            (byte) 0xC0,            // End Collection
    };

    private static final byte[] MOUSE_PART = {
            // ---- マウス (Report ID 2) ----
            0x05, 0x01,             // Usage Page (Generic Desktop)
            0x09, 0x02,             // Usage (Mouse)
            (byte) 0xA1, 0x01,      // Collection (Application)
            (byte) 0x85, ID_MOUSE,  //   Report ID
            0x09, 0x01,             //   Usage (Pointer)
            (byte) 0xA1, 0x00,      //   Collection (Physical)
            0x05, 0x09,             //     Usage Page (Buttons)
            0x19, 0x01,             //     Usage Minimum (1)
            0x29, 0x03,             //     Usage Maximum (3)
            0x15, 0x00,             //     Logical Minimum (0)
            0x25, 0x01,             //     Logical Maximum (1)
            (byte) 0x95, 0x03,      //     Report Count (3)
            0x75, 0x01,             //     Report Size (1)
            (byte) 0x81, 0x02,      //     Input (Data, Variable, Absolute)
            (byte) 0x95, 0x01,      //     Report Count (1)
            0x75, 0x05,             //     Report Size (5)
            (byte) 0x81, 0x03,      //     Input (Constant) パディング
            0x05, 0x01,             //     Usage Page (Generic Desktop)
            0x09, 0x30,             //     Usage (X)
            0x09, 0x31,             //     Usage (Y)
            0x09, 0x38,             //     Usage (Wheel)
            0x15, (byte) 0x81,      //     Logical Minimum (-127)
            0x25, 0x7F,             //     Logical Maximum (127)
            0x75, 0x08,             //     Report Size (8)
            (byte) 0x95, 0x03,      //     Report Count (3)
            (byte) 0x81, 0x06,      //     Input (Data, Variable, Relative)
            (byte) 0xC0,            //   End Collection
            (byte) 0xC0,            // End Collection
    };

    private static final String PREFS = "relay";
    private static final String PREF_KEYBOARD = "keyboard";

    /** キーボードも名乗るか (保存してある設定)。既定はオフ = マウスだけ。 */
    public static boolean keyboardPref(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(PREF_KEYBOARD, false);
    }

    private static void saveKeyboardPref(Context c, boolean on) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(PREF_KEYBOARD, on).apply();
    }

    private static byte[] descriptor(boolean keyboard) {
        if (!keyboard) return MOUSE_PART.clone();
        byte[] d = new byte[KEYBOARD_PART.length + MOUSE_PART.length];
        System.arraycopy(KEYBOARD_PART, 0, d, 0, KEYBOARD_PART.length);
        System.arraycopy(MOUSE_PART, 0, d, KEYBOARD_PART.length, MOUSE_PART.length);
        return d;
    }

    private final Context context;
    private final Listener listener;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Executor executor = Executors.newSingleThreadExecutor();

    private BluetoothAdapter adapter;
    private BluetoothHidDevice hid;
    private BluetoothDevice host;
    private boolean registered;
    private int buttons;
    private boolean keyboard;
    private BluetoothDevice reconnectTo;   // 名乗り方を変えたあと、つなぎ直す相手

    public HidPeripheral(Context context, Listener listener) {
        this.context = context.getApplicationContext();
        this.listener = listener;
        this.keyboard = keyboardPref(this.context);
    }

    public boolean hasKeyboard() { return keyboard; }

    /**
     * キーボードも名乗るかを切り替える。HID の登録をやり直して、つないでいた相手へつなぎ直す。
     * iPhone から見ると、一度切れて、数秒でつながり直す。
     */
    public void setKeyboard(boolean on) {
        saveKeyboardPref(context, on);
        if (on == keyboard && hid != null) return;
        keyboard = on;
        if (hid == null) return;           // まだ始めていなければ、次の開始から効く
        // 外してすぐ登録し直すと、外す処理と行き違って登録が消えることがある (Android 16 で確認)。
        // そこで、プロファイルはつないだまま登録だけ外し、少し待ってから登録し直す
        reconnectTo = host;
        if (host != null) hid.disconnect(host);
        hid.unregisterApp();
        registered = false;
        setHost(host, false);
        status("名乗り方を " + mode() + " に変えています…");
        main.postDelayed(() -> { if (hid != null) register(); }, 1500);
    }

    public boolean isRegistered() { return registered; }
    public boolean isConnected() { return host != null; }
    public BluetoothDevice getHost() { return host; }
    public BluetoothAdapter getAdapter() { return adapter; }

    /** HID プロファイルを取りに行き、取れたらアプリ (マウス+キーボード) として登録する。 */
    public void start() {
        BluetoothManager bm = context.getSystemService(BluetoothManager.class);
        adapter = bm == null ? null : bm.getAdapter();
        if (adapter == null) {
            status("この端末には Bluetooth がありません");
            return;
        }
        if (!adapter.isEnabled()) {
            status("Bluetooth がオフです。オンにしてから「開始」を押してください");
            return;
        }
        boolean ok = adapter.getProfileProxy(context, new BluetoothProfile.ServiceListener() {
            @Override
            public void onServiceConnected(int profile, BluetoothProfile proxy) {
                if (profile != BluetoothProfile.HID_DEVICE) return;
                hid = (BluetoothHidDevice) proxy;
                register();
            }

            @Override
            public void onServiceDisconnected(int profile) {
                if (profile != BluetoothProfile.HID_DEVICE) return;
                hid = null;
                registered = false;
                setHost(null, false);
                status("HID サービスが切れました");
            }
        }, BluetoothProfile.HID_DEVICE);
        if (!ok) status("HID プロファイルを取得できません (この端末は HID デバイス機能に非対応かもしれません)");
        else status("HID プロファイルを取得中…");
    }

    private void register() {
        BluetoothHidDeviceAppSdpSettings sdp = new BluetoothHidDeviceAppSdpSettings(
                "Devilot Relay",
                keyboard ? "Devilot mouse and keyboard" : "Devilot mouse",
                "Devilot",
                keyboard ? BluetoothHidDevice.SUBCLASS1_COMBO : BluetoothHidDevice.SUBCLASS1_MOUSE,
                descriptor(keyboard));

        boolean ok = hid.registerApp(sdp, null, null, executor, new BluetoothHidDevice.Callback() {
            @Override
            public void onAppStatusChanged(BluetoothDevice pluggedDevice, boolean reg) {
                registered = reg;
                status(reg ? "HID (" + mode() + ") として登録しました。iPhone の Bluetooth 設定から接続してください"
                           : "HID の登録が外れました");
                // 以前つないだ相手がいれば、そのまま戻ってくる
                BluetoothDevice back = pluggedDevice != null ? pluggedDevice : reconnectTo;
                if (reg && back != null && hid != null) {
                    reconnectTo = null;
                    status("以前の接続先へつなぎ直します: " + name(back));
                    hid.connect(back);
                }
            }

            @Override
            public void onConnectionStateChanged(BluetoothDevice device, int state) {
                switch (state) {
                    case BluetoothProfile.STATE_CONNECTED:
                        setHost(device, true);
                        status("接続しました: " + name(device));
                        break;
                    case BluetoothProfile.STATE_DISCONNECTED:
                        if (host != null && host.equals(device)) setHost(device, false);
                        status("切断されました: " + name(device));
                        break;
                    case BluetoothProfile.STATE_CONNECTING:
                        status("接続中: " + name(device));
                        break;
                    default:
                        break;
                }
            }

            @Override
            public void onGetReport(BluetoothDevice device, byte type, byte id, int bufferSize) {
                // ホストが現在の状態を聞いてきたら、空のレポートを返す
                byte[] empty = id == ID_MOUSE ? new byte[4] : new byte[8];
                hid.replyReport(device, type, id, empty);
            }

            @Override
            public void onSetProtocol(BluetoothDevice device, byte protocol) {
                status("プロトコル変更の要求: " + protocol);
            }
        });
        if (!ok) status("HID の登録に失敗しました (他のアプリが HID を使っていませんか)");
    }

    /** ペア済みの相手へ、こちらから接続する。 */
    public boolean connect(BluetoothDevice device) {
        if (hid == null || !registered) {
            status("まだ HID として登録されていません");
            return false;
        }
        return hid.connect(device);
    }

    public void disconnect() {
        if (hid != null && host != null) hid.disconnect(host);
    }

    public void stop() {
        if (hid != null) {
            if (host != null) hid.disconnect(host);
            hid.unregisterApp();
            adapter.closeProfileProxy(BluetoothProfile.HID_DEVICE, hid);
        }
        hid = null;
        registered = false;
        host = null;
    }

    // ---------------- マウス ----------------

    /** 相対移動。大きな値は ±127 ずつに分けて送る。 */
    public void move(int dx, int dy) {
        while (dx != 0 || dy != 0) {
            int sx = clamp(dx), sy = clamp(dy);
            sendMouse(buttons, sx, sy, 0);
            dx -= sx;
            dy -= sy;
        }
    }

    public void scroll(int amount) {
        sendMouse(buttons, 0, 0, clamp(amount));
    }

    public void press(int button) {
        buttons |= button;
        sendMouse(buttons, 0, 0, 0);
    }

    public void release(int button) {
        buttons &= ~button;
        sendMouse(buttons, 0, 0, 0);
    }

    public void click(int button) {
        press(button);
        release(button);
    }

    private void sendMouse(int b, int x, int y, int wheel) {
        send(ID_MOUSE, new byte[]{(byte) b, (byte) x, (byte) y, (byte) wheel});
    }

    // ---------------- キーボード ----------------

    /** "マウスのみ" か "マウス + キーボード"。 */
    public String mode() { return keyboard ? "マウス + キーボード" : "マウスのみ"; }

    /** 修飾キーとキーコード 1 つを押して離す。キーボードがオフなら何もしない (false)。 */
    public boolean tapKey(int modifier, int keyCode) {
        if (!keyboard) {
            status("キーボードはオフです (マウスのみ)。使うときはキーボードをオンにしてください");
            return false;
        }
        send(ID_KEYBOARD, new byte[]{(byte) modifier, 0, (byte) keyCode, 0, 0, 0, 0, 0});
        send(ID_KEYBOARD, new byte[8]);
        return true;
    }

    /** ASCII の文字列を打つ。対応していない文字は飛ばして、その数を返す。 */
    public int typeText(String text) {
        if (!keyboard) {
            status("キーボードはオフです (マウスのみ)。使うときはキーボードをオンにしてください");
            return text.length();
        }
        int skipped = 0;
        for (int i = 0; i < text.length(); i++) {
            int[] k = KeyMap.forChar(text.charAt(i));
            if (k == null) { skipped++; continue; }
            tapKey(k[0], k[1]);
        }
        return skipped;
    }

    // ---------------- 共通 ----------------

    private boolean send(byte id, byte[] data) {
        if (hid == null || host == null) return false;
        return hid.sendReport(host, id, data);
    }

    private void setHost(BluetoothDevice device, boolean connected) {
        host = connected ? device : null;
        main.post(() -> listener.onConnectionChanged(device, connected));
    }

    private void status(String message) {
        main.post(() -> listener.onStatus(message));
    }

    static String name(BluetoothDevice d) {
        if (d == null) return "(なし)";
        String n = d.getName();
        return n != null ? n : d.getAddress();
    }

    private static int clamp(int v) {
        return Math.max(-127, Math.min(127, v));
    }
}
