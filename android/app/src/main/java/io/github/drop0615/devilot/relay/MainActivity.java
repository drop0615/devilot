package io.github.drop0615.devilot.relay;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.Switch;
import android.widget.EditText;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/**
 * 手順 1: Android をマウスとして iPhone につなぎ、手で動かせるか確かめる画面。
 */
@SuppressLint("MissingPermission")
public class MainActivity extends Activity implements HidPeripheral.Listener {

    private static final int REQ_PERMS = 1;
    private static final int REQ_DISCOVERABLE = 2;
    private static final int REQ_NOTIFY = 3;

    private TextView connection, status, speedLabel;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        connection = findViewById(R.id.connection);
        status = findViewById(R.id.status);
        speedLabel = findViewById(R.id.speedLabel);

        findViewById(R.id.start).setOnClickListener(v -> {
            if (hasPermissions()) startRelay();
            else requestPermissions(requiredPermissions(), REQ_PERMS);
        });
        findViewById(R.id.discoverable).setOnClickListener(v -> {
            Intent i = new Intent(BluetoothAdapter.ACTION_REQUEST_DISCOVERABLE);
            i.putExtra(BluetoothAdapter.EXTRA_DISCOVERABLE_DURATION, 300);
            startActivityForResult(i, REQ_DISCOVERABLE);
        });
        findViewById(R.id.connect).setOnClickListener(v -> pickHost());

        // 既定はマウスだけ。キーボードも名乗ると iPhone の画面キーボードが出なくなるので、要るときだけオンにする
        Switch kb = findViewById(R.id.keyboard);
        kb.setChecked(HidPeripheral.keyboardPref(this));
        kb.setOnCheckedChangeListener((v, on) -> {
            HidPeripheral h = HidService.peripheral();
            if (h != null) h.setKeyboard(on);
            else getSharedPreferences("relay", MODE_PRIVATE).edit().putBoolean("keyboard", on).apply();
        });

        TouchpadView pad = findViewById(R.id.touchpad);
        pad.setSink(new TouchpadView.Sink() {
            @Override public void move(int dx, int dy) { HidPeripheral h = HidService.peripheral(); if (h != null) h.move(dx, dy); }
            @Override public void click() { HidPeripheral h = hid(); if (h != null) h.click(HidPeripheral.BUTTON_LEFT); }
            @Override public void scroll(int amount) { HidPeripheral h = HidService.peripheral(); if (h != null) h.scroll(amount); }
        });

        SeekBar speed = findViewById(R.id.speed);
        speed.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                float f = Math.max(1, p) / 10f;
                pad.setSpeed(f);
                speedLabel.setText(String.format("速さ %.1f", f));
            }
            @Override public void onStartTrackingTouch(SeekBar s) {}
            @Override public void onStopTrackingTouch(SeekBar s) {}
        });

        findViewById(R.id.left).setOnClickListener(v -> { HidPeripheral h = hid(); if (h != null) h.click(HidPeripheral.BUTTON_LEFT); });
        findViewById(R.id.right).setOnClickListener(v -> { HidPeripheral h = hid(); if (h != null) h.click(HidPeripheral.BUTTON_RIGHT); });
        // 大きく左上へ動かして、ポインターを隅に寄せる (位置合わせの基準)
        findViewById(R.id.corner).setOnClickListener(v -> { HidPeripheral h = hid(); if (h != null) h.move(-3000, -3000); });
        // 同じ量を送ったとき iPhone 上でどれだけ動くかを見るため
        findViewById(R.id.step).setOnClickListener(v -> { HidPeripheral h = hid(); if (h != null) h.move(100, 0); });

        EditText text = findViewById(R.id.text);
        Button type = findViewById(R.id.type);
        type.setOnClickListener(v -> {
            HidPeripheral h = hid();
            if (h == null) return;
            int skipped = h.typeText(text.getText().toString());
            if (skipped > 0) toast(skipped + " 文字は送れませんでした (英数字と記号のみ対応)");
            text.setText("");
        });
        text.setOnEditorActionListener((v, actionId, event) -> { type.performClick(); return true; });
        findViewById(R.id.enter).setOnClickListener(v -> { HidPeripheral h = hid(); if (h != null) h.tapKey(0, KeyMap.ENTER); });
    }

    @Override
    protected void onStart() {
        super.onStart();
        HidService.setUiListener(this);
    }

    @Override
    protected void onStop() {
        HidService.setUiListener(null);
        super.onStop();
    }

    private void startRelay() {
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFY);
        }
        HidService.start(this);
    }

    /** 動いている HID。まだ「開始」していなければ、何もしない空の相手を返さず null を返す。 */
    private HidPeripheral hid() {
        HidPeripheral p = HidService.peripheral();
        if (p == null) toast("先に「開始」を押してください");
        return p;
    }

    // ---------------- 接続先の選択 ----------------

    private void pickHost() {
        HidPeripheral hid = hid();
        if (hid == null || hid.getAdapter() == null) return;
        Set<BluetoothDevice> bonded = hid.getAdapter().getBondedDevices();
        List<BluetoothDevice> list = new ArrayList<>(bonded);
        if (list.isEmpty()) {
            toast("ペア済みの端末がありません。iPhone の設定 > Bluetooth から接続してください");
            return;
        }
        String[] names = new String[list.size()];
        for (int i = 0; i < list.size(); i++) names[i] = HidPeripheral.name(list.get(i));
        new AlertDialog.Builder(this)
                .setTitle("つなぐ端末")
                .setItems(names, (d, which) -> {
                    if (!hid.connect(list.get(which))) toast("接続を始められませんでした");
                })
                .setNegativeButton(hid.isConnected() ? "今の接続を切る" : "閉じる", (d, w) -> hid.disconnect())
                .show();
    }

    // ---------------- 権限 ----------------

    private String[] requiredPermissions() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            return new String[]{
                    Manifest.permission.BLUETOOTH_CONNECT,
                    Manifest.permission.BLUETOOTH_ADVERTISE,
                    Manifest.permission.BLUETOOTH_SCAN,
            };
        }
        return new String[0]; // Android 11 以前はインストール時に許可済み
    }

    private boolean hasPermissions() {
        for (String p : requiredPermissions()) {
            if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) return false;
        }
        return true;
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        if (code != REQ_PERMS) return;
        if (hasPermissions()) startRelay();
        else onStatus("Bluetooth の権限が必要です");
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code == REQ_DISCOVERABLE) {
            onStatus(result == RESULT_CANCELED
                    ? "見つけてもらう設定が拒否されました"
                    : "iPhone から見えるようになりました (" + result + " 秒)。iPhone の設定 > Bluetooth で端末名をタップ");
        }
    }

    // ---------------- HidPeripheral.Listener ----------------

    @Override
    public void onStatus(String message) {
        status.setText(message);
    }

    @Override
    public void onConnectionChanged(BluetoothDevice device, boolean connected) {
        connection.setText(connected ? "接続中: " + HidPeripheral.name(device) : "未接続");
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_SHORT).show();
    }
}
