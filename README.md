# Devilot (デバイロット)

**Drive a real iPhone and Android phone from a Windows PC (or a Mac) — no Xcode, no jailbreak.**
An Android phone acts as a Bluetooth mouse/keyboard for the iPhone, the iPhone screen comes back over AirPlay,
and a small Python toolkit aims the pointer by watching the screen. Write test steps in YAML, get an HTML report
with screenshots, or let Claude Code drive the devices through an MCP server.

---

Windows の PC (Mac でも) から、iPhone と Android の実機を自動で操作する QA 用の道具。
名前は Device + Pilot から (「悪魔的に楽になる」の意味も少し)。

- iPhone の画面を PC で見ながら、タップ・文字入力・キー操作をする (Xcode も脱獄もいらない)
- 同じ手順ファイル (YAML) を、iPhone と Android の両方で流す。結果はスクリーンショット付きの HTML
- Claude Code から MCP で呼び出して、ブラウザゲームなどの実機確認を任せる

## 仕組み

iPhone は、外から自動で操作する道が Mac 以外にほとんどない。
そこで **Android のスマホを Bluetooth のマウス・キーボードにして** iPhone を動かし、
画面は **AirPlay で PC に受け取って** 見る。

```mermaid
flowchart LR
    AI["Claude Code<br/>(AI に頼む)"] -->|呼び出す| DV
    SC["手順ファイル<br/>(YAML)"] -->|流す| DV
    REP["結果レポート<br/>(スクリーンショット付き)"] <-.-|残す| DV["Devilot 本体 (PC)<br/>画面を見て、押す場所を決める"]

    subgraph IOS["iPhone を動かすとき"]
        direction LR
        RELAY["中継役の Android<br/>(マウスになる)"] ==>|"Bluetooth<br/>マウスで操作"| IPHONE["iPhone"]
        UX["PC の UxPlay<br/>(画面の受け取り)"] <-.-|"AirPlay<br/>画面を映す"| IPHONE
    end

    subgraph AND["Android を動かすとき"]
        direction LR
        ANDROID["Android<br/>(試す端末)"]
    end

    DV ==>|"USB<br/>動かし方を送る"| RELAY
    DV <-.-|画面| UX
    DV <==>|"USB (adb)<br/>操作も画面も"| ANDROID

    classDef device fill:#eef6ff,stroke:#3b82f6,color:#1e3a8a
    classDef tool fill:#f6f6f6,stroke:#888,color:#222
    class RELAY,IPHONE,ANDROID device
    class AI,SC,DV,REP,UX tool
```

| 部分 | やり方 |
|---|---|
| iPhone を動かす | 中継役の Android が `BluetoothHidDevice` (Android 9+) でマウス + キーボードになる。iPhone は AssistiveTouch でマウスを受け付ける |
| iPhone の画面 | [UxPlay](https://github.com/FDH2/UxPlay) (オープンソースの AirPlay 受信) を窓なしで動かし、1 コマずつ画像で受け取る |
| 狙った所を押す | マウスは相対移動しか送れず、iPhone は速い動きを加速する。そこで「隅に寄せる → 小さく刻んで動かす → 映像でポインターを探してずれを直す」。2 px 前後で当たる |
| Android を動かす | adb で直接 (スクリーンショット、`input tap` など) |

## 必要なもの

- Windows 10/11 の PC か Mac (Python 3.10+、Android SDK の `adb`)。Mac はまだ実機で確かめていない
- 中継役の Android (Android 9 以降。Pixel 9a / Android 16 で確認)
- iPhone (iPhone 16e / iOS で確認)。PC と同じネットワークにいること
- UxPlay (自分で組み立てる: [Windows](docs/uxplay-windows.md) / [Mac](docs/uxplay-mac.md))

## はじめかた

### 1. 中継アプリを Android に入れる

```powershell
cd android
.\gradlew installDebug
```

Android で **Devilot Relay** を開き「開始」→ Bluetooth の権限を許可 →「見つけてもらう」。

### 2. iPhone をつなぐ

1. 設定 > アクセシビリティ > タッチ > **AssistiveTouch** をオン
2. 設定 > Bluetooth で Android の端末名をタップしてペアリング (Relay の画面に「接続中: …」と出る)

### 3. PC の準備

```powershell
pip install -r requirements.txt
python tools/devilot.py airplay start   # UxPlay を窓なしで起動
```

iPhone のコントロールセンター > 画面ミラーリング > **Devilot** を選ぶ。初回は Windows ファイアウォールで `uxplay.exe` を許可する。

位置合わせ (`calibrate`) は、iPhone で**設定アプリのトップなど、明るくて単純な画面**を開いてから行う。
ホーム画面では、ポインターが乗ったアイコンやウィジェットが大きくなって取り違えるので、失敗する。

```powershell
python tools/devilot.py calibrate       # 位置合わせ (ミラーリングをつなぎ直したら毎回)
python tools/devilot.py shot out/now.png
python tools/devilot.py tap 233 1000    # 映像の (233, 1000) を押す
```

### 4. 手順ファイルを流す

```yaml
# scenarios/example.yaml
name: サイトを開いてボタンを押す
steps:
  - open_url: https://example.com/
  - wait_stable: 20
  - tap: {image: templates/start-button.png}   # 見た目で探して押す
  - wait_image: {image: templates/next-screen.png, timeout: 30}
  - shot: 次の画面
```

```powershell
python tools/scenario.py scenarios/example.yaml                       # iPhone
$env:DEVILOT_TARGET = "android"; python tools/scenario.py scenarios/example.yaml   # Android
```

結果は `out/runs/<日時>/report.html`。書ける手順の一覧は [docs/step5-scenario.md](docs/step5-scenario.md)。

### 5. Claude Code から使う

このリポジトリの [`.mcp.json`](.mcp.json) に MCP サーバー `devilot` を登録してある。
このフォルダで Claude Code を開くと使ってよいか聞かれるので許可する (Mac は `.mcp.json` の `python` を `python3` に)。
画面を撮る・押す・打つ・URL を開く・手順を流す、などの道具が使える ([一覧](docs/step6-7-android-and-claude.md#7-claude-code-から使う-mcp))。

## 設定 (環境変数)

| 変数 | 意味 | 既定 |
|---|---|---|
| `DEVILOT_TARGET` | 操作する端末 `iphone` / `android` | `out/target.txt`、なければ `iphone` |
| `DEVILOT_RELAY_SERIAL` | 中継役 Android の adb シリアル | (1 台だけならいらない) |
| `DEVILOT_ANDROID_SERIAL` | 操作する Android の adb シリアル | (同上) |
| `DEVILOT_UXPLAY` | UxPlay の場所 | `../devilot-deps/uxplay/build/uxplay(.exe)`、なければ PATH の `uxplay` |
| `DEVILOT_GST_BIN` | UxPlay が使う DLL (GStreamer など) の場所。Windows だけ | `C:\msys64\ucrt64\bin` |

## できないこと・注意

- **中継は既定でマウスだけ。** キーボードとしても名乗ると、iPhone は「物理キーボードがある」と見て画面のキーボードを出さなくなるため。
  PC から文字やキー (⌘L など) を送るときだけ `python tools/devilot.py relay keyboard on` (中継アプリの「キーボードも使う」でも同じ)。
  切り替えは数秒で、ペアリングはやり直さなくてよい。ただし iPhone は**ペアリングしたときの名乗り方を覚えている**。
  以前の版 (マウス + キーボード) でペアリングした iPhone は、一度「このデバイスの登録を解除」してペアリングし直すと、画面のキーボードが出るようになる
- iPhone に打てる文字は英数字と記号だけ (US 配列)。日本語は打てない
- iPhone はボタンの上でポインターの形が変わるので、映像で見つからないことがある (そのときは見込みの位置を信じる)
- ミラーリングをつなぎ直したり、端末の向きを変えたら `calibrate` をやり直す
- しばらく置くと中継と iPhone の Bluetooth が切れることがある → `python tools/devilot.py relay restart`
- iPhone を PC にケーブルでつなぐと「写真やビデオへのアクセス」の確認が出て、キー入力を横取りする。AirPlay にケーブルはいらない
- パスワードの入力 (Basic 認証など) は人がする

## 作った記録

1. [Android を Bluetooth マウスにして iPhone を動かす](docs/step1-android-mouse.md) (加速の測定も)
2. [PC から Android へ指示を送る](docs/step1-android-mouse.md#pc-から直接動かす-仮の道)
3. 〜 4. [画面を見て、狙った所を押す](docs/step3-4-camera-tap.md) (AirPlay と、予備のカメラ方式)
5. [手順ファイルとレポート](docs/step5-scenario.md)
6. 〜 7. [Android でも同じ手順 / Claude Code (MCP)](docs/step6-7-android-and-claude.md)

例の手順は [`scenarios/`](scenarios) にある。公開しない手順は `scenarios/local/` に置くと git に入らない。

## ライセンス

[MIT](LICENSE)。

UxPlay (GPLv3) はこのリポジトリに含めていない。各自で組み立てて、別のプログラムとして起動して使う。
