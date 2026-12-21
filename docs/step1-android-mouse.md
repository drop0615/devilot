# 手順 1: Android をマウスとして iPhone につなぐ

目的: 中継役の Android を Bluetooth のマウス・キーボードにして、iPhone のポインターを手で動かせるか確かめる。

アプリ: [`android/`](../android) の **Devilot Relay** (Android 9 以降)。

## 1. ビルドして入れる

Android を USB でつなぎ、USB デバッグをオンにしてから:

```powershell
cd android
.\gradlew installDebug
```

(APK だけ欲しいときは `.\gradlew assembleDebug` → `app\build\outputs\apk\debug\app-debug.apk`)

## 2. iPhone 側の準備

1. 設定 > アクセシビリティ > タッチ > **AssistiveTouch** をオン
2. (あとで) 同じ画面の「ポインタデバイス」で速さや表示を確認できる

## 3. つなぐ

1. Android で Devilot Relay を開き **開始** → Bluetooth の権限を許可
   - 「HID として登録しました」と出れば OK
   - 「HID プロファイルを取得できません」と出たら、その端末は HID デバイス機能が使えない (メーカーが外していることがある)
2. **見つけてもらう** → 許可 (300 秒、ほかの端末から見えるようになる)
3. iPhone の 設定 > Bluetooth で、Android の端末名をタップしてペアリング
4. Android の上に「接続中: (iPhone の名前)」と出れば成功
5. 2 回目からは **開始** → **接続先…** で iPhone を選べばつながる

## 4. 確かめること

| 項目 | やり方 | 結果 |
|---|---|---|
| ポインターが出る | つないだ直後、iPhone に丸いポインターが出るか | |
| 動く | タッチパッドをなぞる | |
| クリックできる | タッチパッドをタップ / 「左クリック」でアプリが開くか | |
| スクロール | 2 本指で上下 | |
| 隅に寄せられる | 「左上の隅へ」で、ポインターが必ず左上に行くか (手順 4 の基準になる) | |
| 移動量 | 「左上の隅へ」→「右へ 100」を何回か押し、1 回で何 pt 動くか。毎回同じか | |
| 文字入力 | Safari のアドレス欄をタップして英数字を送る | |
| つなぎ直し | アプリを閉じて開き直し、「開始」だけで戻るか | |

「移動量」は手順 4 (狙った場所を押す) で一番大事。iPhone 側の「ポインタデバイス」>「トラッキング速度」を変えると、どう変わるかもメモしておく。

## 分かっている制限

- 常駐サービスにしたので、アプリを裏に回してもつながったまま。止めるときは通知の「停止」
- 文字は US 配列の英数字と記号だけ。日本語は送れない

## 結果 (2026-12-21, Pixel 9a / Android 16 → iPhone16e)

- ペアリング・接続: できた。2 回目からは「開始」だけで自動でつながり直す
- ポインター: 出る、動く
- 左上の隅へ: 寄る
- 右へ 100: 1 回で画面幅の 40〜45% ほど。1 回目と 2 回目はほぼ同じ量 (3 回目で右端に着く)
  → 1 単位が大きいので、細かく当てるには小さい値で刻む必要がある

### 移動量の測定 (Pixel のカメラ越し、メモアプリに線を描いて測る)

- 同じ合計 100 でも、**100 を 1 回** = 画面幅の約 44%、**10 を 40ms おきに 10 回** = 約 22%。iPhone は速い動きを伸ばす (加速)
- 10 ずつゆっくり刻むと、**回数と距離はぴったり比例**した (映像上の長さ)

  | 回数 (10 ずつ) | 5 | 10 | 15 | 20 |
  |---|---|---|---|---|
  | 長さ (px) | 47 | 94 | 140 | 186 |

  → 1 回 (10) あたり約 9.3 px = 画面幅の約 2.1%。縦も同じ割合
- 「左上の隅へ」からの書き出し位置は毎回そろう
- 結論: **隅へ寄せる → 10 ずつゆっくり刻む** で、狙った場所を計算で当てられそう (手順 4 の土台)
- Android 16 では、Relay を裏に回すと HID の登録が外れた → 常駐サービス (通知が出る) にして解決

## PC から直接動かす (仮の道)

常駐サービスに adb でコマンドを送れる。サービスは `DUMP` 権限で守っているので、adb からは送れるが、ほかのアプリからは送れない。

```powershell
adb shell am start-foreground-service -n io.github.drop0615.devilot.relay/.HidService                                   # 開始
adb shell am start-foreground-service -n io.github.drop0615.devilot.relay/.HidService -a io.github.drop0615.devilot.relay.CORNER       # 左上へ
adb shell am start-foreground-service -n io.github.drop0615.devilot.relay/.HidService -a io.github.drop0615.devilot.relay.MOVE --ei dx 100 --ei dy 0
adb shell am start-foreground-service -n io.github.drop0615.devilot.relay/.HidService -a io.github.drop0615.devilot.relay.CLICK
```

ほかに `RCLICK`, `SCROLL --ei amount N`, `TYPE --es text abc` がある。

## 画面を見る案: Pixel のカメラで iPhone を撮る

Pixel のカメラアプリを開いたまま iPhone に向け、`adb exec-out screencap -p` で撮ると、iPhone の画面とポインターが PC から見える。
AirPlay なしで手順 3 (画面を見る) の代わりになるかもしれない。ただし中継役 1 台で、マウスとカメラを兼ねることになる。
