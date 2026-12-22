# UxPlay を Windows で組み立てる

Devilot は iPhone の画面を [UxPlay](https://github.com/FDH2/UxPlay) (GPLv3、オープンソースの AirPlay 受信) で受け取る。
Windows 用の完成版は配られていないので、MSYS2 で組み立てる。ここに書いた形で 2026-12-21 に動いた。

## 1. MSYS2 を入れる

[MSYS2 の公式](https://www.msys2.org/) から入れる (既定は `C:\msys64`)。
入れる前の確かめ方 (ハッシュと署名) は公式の [installer のページ](https://www.msys2.org/docs/installer/) にある。

UCRT64 のシェルで:

```bash
pacman -Syu
pacman -S --needed git \
  mingw-w64-ucrt-x86_64-cmake mingw-w64-ucrt-x86_64-ninja mingw-w64-ucrt-x86_64-gcc \
  mingw-w64-ucrt-x86_64-pkgconf mingw-w64-ucrt-x86_64-openssl mingw-w64-ucrt-x86_64-libplist \
  mingw-w64-ucrt-x86_64-gstreamer mingw-w64-ucrt-x86_64-gst-plugins-base \
  mingw-w64-ucrt-x86_64-gst-plugins-good mingw-w64-ucrt-x86_64-gst-plugins-bad \
  mingw-w64-ucrt-x86_64-gst-libav
```

`pacman` は既定で署名のない部品を入れない (`/etc/pacman.conf` の `SigLevel = Required`)。

## 2. UxPlay を組み立てる

Devilot の隣 (`../devilot-deps/uxplay`) に置くと、設定なしで見つかる。

```bash
git clone https://github.com/FDH2/UxPlay.git uxplay
cd uxplay
git checkout 026f9ba0a59d41002958e32f594c50d4be12c687   # 確かめた版 (1.74 系)
mkdir -p build && cd build
cmake -G Ninja ..
ninja
```

1.74 系は、iPhone から見つけてもらう仕組み (mDNS) を中に持っているので、Apple の Bonjour はいらない。

ほかの場所に置いたときは:

```powershell
$env:DEVILOT_UXPLAY  = "D:\tools\uxplay\build\uxplay.exe"
$env:DEVILOT_GST_BIN = "C:\msys64\ucrt64\bin"     # UxPlay が使う DLL の場所
```

## 3. 動かす

```powershell
python tools/devilot.py airplay start
```

- 初回は Windows ファイアウォールの確認が出るので `uxplay.exe` を許可する
- iPhone のコントロールセンター > 画面ミラーリング > **Devilot**
- 窓は出ない。映像は `out/frames/` に JPEG で 1 コマずつ書かれる
  (UxPlay の `-vs "jpegenc ! multifilesink ..."`。UxPlay は `-vs` の文字列をそのまま GStreamer の流れに足すので、窓の代わりにファイルへ書かせられる)

## 引っかかりやすい所 (2026-12-22、別の PC で入れたとき)

- **MSYS2 のインストーラーが 10 分以上止まる。** `pacman-key --refresh-keys` (鍵サーバーへの通信) で待っていた。
  その `gpg` を止めたら先へ進み、インストールは終わった
- **PowerShell 5.1 から `bash -lc '...'` に `"` 入りのコマンドを渡すと、引用符が落ちる。** スクリプトファイルにして渡すと確実
- **winget で入れた adb が、最初の `adb devices` で固まる。** サーバーが立ち上がっていなかった。
  別の窓で `adb nodaemon server` を動かしたままにすると使えた
- **画面ミラーリングの一覧に「Devilot」が 2 つ出る。** 別の PC の UxPlay が動いたままになっている。
  名前は同じで見分けられないので、使わないほうの PC で `python tools/devilot.py airplay stop`
