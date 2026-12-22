"""Devilot: PC から中継役の Android を通して iPhone を操作する。

操作する端末 (out/target.txt か環境変数 DEVILOT_TARGET で切り替え):
  iphone   中継役の Android を Bluetooth マウスにして動かす (既定)
  android  adb で直接動かす。座標は Android のスクリーンショット上の px
           (どの端末か: DEVILOT_ANDROID_SERIAL。中継役は DEVILOT_RELAY_SERIAL)

iPhone の画面の見方は 2 通り (out/source.txt で切り替え):
  airplay  UxPlay (AirPlay 受信) で iPhone の画面そのものを受け取る (既定)
  camera   中継役の Pixel のカメラで iPhone を撮る (カメラアプリを前に出しておく)
座標はすべて「その映像の上の px」で指定する。

  python tools/devilot.py airplay start|stop    UxPlay を裏で起動 / 停止 (iPhone から「Devilot」へミラーリング)
  python tools/devilot.py target iphone|android 操作する端末を切り替える
  python tools/devilot.py source airplay|camera 画面の見方を切り替える
  python tools/devilot.py key cmd+l | type TEXT | open URL
  python tools/devilot.py relay restart         中継を起こし直す (iPhone との Bluetooth が切れたとき)
  python tools/devilot.py relay keyboard on|off 中継がキーボードも名乗るか (既定 off = マウスだけ。on の間は iPhone の画面キーボードが出ない)
  python tools/devilot.py shot [out.png]        今の映像を保存
  python tools/devilot.py calibrate             位置合わせ (ポインターを動かして映像上で測る。設定アプリなど明るく単純な画面で。ホーム画面は不可)
  python tools/devilot.py point X Y             映像上の (X, Y) へポインターを動かす (押さない)
  python tools/devilot.py tap X Y               映像上の (X, Y) を押す
  python tools/devilot.py corner | click        そのまま送る

マウスの約束 (手順 1 で測った):
  - 左上の隅へ寄せると、位置がそろう (基準)
  - 1 回 10 以下の移動を 40ms おきに送ると、移動量と距離が比例する (速く送ると iPhone が加速する)
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
CALIB = OUT / "calibration.json"

SOURCE_FILE = OUT / "source.txt"
FRAMES = OUT / "frames"          # UxPlay が 1 コマずつ JPEG を書く所
WINDOWS = os.name == "nt"


def _find_uxplay():
    """UxPlay の場所。環境変数 DEVILOT_UXPLAY > このリポジトリの隣の devilot-deps/uxplay/build > PATH の uxplay。"""
    if os.environ.get("DEVILOT_UXPLAY"):
        return Path(os.environ["DEVILOT_UXPLAY"])
    built = ROOT.parent / "devilot-deps" / "uxplay" / "build" / ("uxplay.exe" if WINDOWS else "uxplay")
    if built.exists():
        return built
    found = shutil.which("uxplay")
    return Path(found) if found else built


UXPLAY = _find_uxplay()
# UxPlay が使う GStreamer などの DLL の場所。Windows (MSYS2 UCRT64 で組み立てたとき) だけ要る。
# Mac / Linux は、Homebrew などで入れた場所が最初から見えるので要らない (指定すれば PATH の先頭に足す)
GST_BIN = os.environ.get("DEVILOT_GST_BIN", r"C:\msys64\ucrt64\bin" if WINDOWS else "")
UXPLAY_PID = OUT / "uxplay.pid"

SERVICE = "io.github.drop0615.devilot.relay/.HidService"
STEP = 10          # 1 回で送る量 (これ以下なら加速しない)
STEP_MS = 40       # 送る間隔
SETTLE = 0.7       # 動かしてから映像が追いつくまで待つ秒数

ORIGIN = (30, 30)  # 隅から少し入った基準点 (隅だとポインターが半分隠れる)
SPAN = 150         # 校正で動かす量


# ---------------------------------------------------------------- adb

def adb(*args, binary=False, serial=None):
    pre = ["-s", serial] if serial else []
    r = subprocess.run(["adb", *pre, *args], capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode(errors="replace")


def target():
    t = os.environ.get("DEVILOT_TARGET")
    if t:
        return t
    f = OUT / "target.txt"
    return f.read_text(encoding="utf-8").strip() if f.exists() else "iphone"


RELAY_SERIAL = os.environ.get("DEVILOT_RELAY_SERIAL")
ANDROID_SERIAL = os.environ.get("DEVILOT_ANDROID_SERIAL")


def relay(action, **extras):
    args = ["shell", "am", "start-foreground-service", "-n", SERVICE, "-a", f"io.github.drop0615.devilot.relay.{action}"]
    for k, v in extras.items():
        if isinstance(v, bool):
            args += ["--ez", k, "true" if v else "false"]
        elif isinstance(v, str):
            # adb shell は向こうの sh で解釈し直すので、文字列は ' で囲む
            args += ["--es", k, "'" + v.replace("'", "'\\''") + "'"]
        else:
            args += ["--ei", k, str(v)]
    adb(*args, serial=RELAY_SERIAL)


KEYS = {"enter": 0x28, "esc": 0x29, "backspace": 0x2A, "tab": 0x2B, "space": 0x2C,
        "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52}
MODS = {"ctrl": 1, "shift": 2, "alt": 4, "cmd": 8}


def key(combo):
    """"cmd+l" や "enter" のようなキーを 1 回押す。"""
    if target() == "android":
        return android.key(combo)
    *mods, k = combo.lower().split("+")
    m = sum(MODS[x] for x in mods)
    code = KEYS.get(k) or (0x04 + ord(k) - ord("a") if len(k) == 1 and k.isalpha() else None)
    if code is None:
        raise SystemExit(f"知らないキー: {combo}")
    need_keyboard()
    relay("KEY", mod=m, code=code)


def need_keyboard():
    """iPhone へキーを送る前に、中継がキーボードも名乗っているか確かめる (既定はマウスだけ)。"""
    if not relay_keyboard():
        raise SystemExit("中継はマウスのみです。キー入力を使うときは: python tools/devilot.py relay keyboard on\n"
                         "(オンの間は iPhone の画面キーボードが出なくなる)")


def type_text(text):
    if target() == "android":
        return android.type_text(text)
    need_keyboard()
    relay("TYPE", text=text)
    time.sleep(0.05 * len(text) + 0.3)


def source():
    if SOURCE_FILE.exists():
        return SOURCE_FILE.read_text(encoding="utf-8").strip()
    return "airplay"


def shot():
    """今の映像を BGR 画像で返す。"""
    if target() == "android":
        return android.shot()
    if source() == "camera":
        png = adb("exec-out", "screencap", "-p", binary=True, serial=RELAY_SERIAL)
        return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    return airplay_frame()


# ---------------------------------------------------------------- AirPlay (UxPlay)

def airplay_start():
    """UxPlay を窓なしで起動する。映像は FRAMES に JPEG で書かれる (新しい数枚だけ残る)。"""
    if not UXPLAY.exists():
        doc = "docs/uxplay-windows.md" if WINDOWS else "docs/uxplay-mac.md"
        raise SystemExit(f"UxPlay が見つかりません: {UXPLAY}\n入れ方は {doc}。場所は環境変数 DEVILOT_UXPLAY で指定できる")
    airplay_stop(quiet=True)
    FRAMES.mkdir(parents=True, exist_ok=True)
    for f in FRAMES.glob("*.jpg"):
        f.unlink()
    loc = (FRAMES / "f%06d.jpg").as_posix()
    # UxPlay は -vs の 1 語目を sink、残りをその後ろへそのまま足す。
    # なので「jpegenc ! multifilesink ...」と書くと、JPEG にしてファイルへ書く流れになる。
    vs = f"jpegenc quality=92 ! multifilesink location={loc} max-files=5"
    env = dict(os.environ)
    if GST_BIN:
        env["PATH"] = GST_BIN + os.pathsep + env.get("PATH", "")
    log = open(OUT / "uxplay.log", "w", encoding="utf-8")
    # この道具が終わっても UxPlay は動き続けるよう、切り離して起動する
    detach = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS} if WINDOWS
              else {"start_new_session": True})
    p = subprocess.Popen([str(UXPLAY), "-n", "Devilot", "-nh", "-p", "-fps", "15", "-vs", vs],
                         env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **detach)
    UXPLAY_PID.write_text(str(p.pid))
    print(f"UxPlay を起動しました (pid {p.pid})。iPhone のコントロールセンター > 画面ミラーリング > Devilot")


def airplay_stop(quiet=False):
    if UXPLAY_PID.exists():
        pid = UXPLAY_PID.read_text().strip()
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
        else:
            try:
                os.killpg(int(pid), signal.SIGTERM)   # start_new_session で起動したので、組ごと止める
            except (ProcessLookupError, PermissionError, ValueError):
                pass
        UXPLAY_PID.unlink()
        if not quiet:
            print(f"UxPlay を止めました (pid {pid})")
    elif not quiet:
        print("動いている UxPlay は見つかりません")


def airplay_frame(timeout=5.0):
    """いちばん新しい、書き終わった JPEG を読む。画面が動かない間は新しいコマが来ないので、古くても最新を使う。"""
    end = time.time() + timeout
    while time.time() < end:
        files = sorted(FRAMES.glob("f*.jpg"))
        for f in reversed(files):
            try:
                data = f.read_bytes()
            except OSError:
                continue
            if len(data) > 4 and data[-2:] == b"\xff\xd9":   # 書きかけでない
                img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    return img
        time.sleep(0.1)
    raise SystemExit("AirPlay の映像がありません。airplay start のあと、iPhone から Devilot へミラーリングしてください")


# ---------------------------------------------------------------- マウス

def corner():
    relay("CORNER")
    time.sleep(0.3)


def _steps(dx, dy, n):
    if n <= 0:
        return
    relay("STEPS", dx=dx, dy=dy, n=n, ms=STEP_MS)
    time.sleep(n * STEP_MS / 1000 + 0.15)


def move_slow(dx, dy):
    """加速しないように、縦横それぞれ STEP ずつ刻んで動かす。"""
    for d, axis in ((int(round(dx)), 0), (int(round(dy)), 1)):
        if d == 0:
            continue
        s = 1 if d > 0 else -1
        n, rest = divmod(abs(d), STEP)
        v = (s * STEP, 0) if axis == 0 else (0, s * STEP)
        _steps(*v, n)
        if rest:
            r = (s * rest, 0) if axis == 0 else (0, s * rest)
            _steps(*r, 1)


def go_origin():
    corner()
    move_slow(*ORIGIN)


# ---------------------------------------------------------------- ポインター探し

def screen_roi(frame):
    """映像の中の iPhone の画面 (いちばん大きい明るい四角) の範囲 (x, y, w, h)。見つからなければ None。"""
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    _, m = cv2.threshold(g, 170, 255, cv2.THRESH_BINARY)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(c)
    if w * h < 0.02 * g.size or not (0.3 < w / h < 1.0):
        return None
    return (x, y, w, h)


def blobs(before, after, roi=None, min_area=60, max_area=2500, either=False):
    """2 枚の映像で、暗くなった丸い所 (= ポインターが今居る所) の中心を返す。

    ポインターは明るい画面の上の灰色の丸なので、来た所は暗くなり、去った所は明るくなる。
    """
    a = cv2.GaussianBlur(cv2.cvtColor(before, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.int16)
    b = cv2.GaussianBlur(cv2.cvtColor(after, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.int16)
    darker = (np.abs(a - b) if either else np.clip(a - b, 0, 255)).astype(np.uint8)
    if roi is not None:
        x, y, w, h = roi
        mask = np.zeros_like(darker)
        mask[y:y + h, x:x + w] = 255
        darker = cv2.bitwise_and(darker, mask)
    _, m = cv2.threshold(darker, 25, 255, cv2.THRESH_BINARY)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, _, stats, cents = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        fill = area / max(w * h, 1)
        if min_area <= area <= max_area and 0.6 < w / max(h, 1) < 1.6 and fill > 0.5:
            out.append((float(cents[i][0]), float(cents[i][1]), int(area)))
    return out


def find_new(before, after, old_xy=None, pick=None, roi=None, expect=None, radius=45):
    """after でのポインターの位置。候補が複数なら old_xy (前の位置) から一番遠いものを選ぶ。

    暗い所の上ではポインターが暗くならないので、見つからなければ明暗どちらの変化も見て、
    expect (居るはずの位置) に一番近いものを選ぶ。
    """
    c = blobs(before, after, roi=roi)
    if expect is not None:
        near = [p for p in c if np.hypot(p[0] - expect[0], p[1] - expect[1]) <= radius]
        if not near:
            near = [p for p in blobs(before, after, roi=roi, either=True)
                    if np.hypot(p[0] - expect[0], p[1] - expect[1]) <= radius]
        if near:
            near.sort(key=lambda p: np.hypot(p[0] - expect[0], p[1] - expect[1]))
            return np.array(near[0][:2])
        return None
    if not c:
        return None
    if old_xy is not None:
        c.sort(key=lambda p: -np.hypot(p[0] - old_xy[0], p[1] - old_xy[1]))
    elif pick == "top_left":
        c.sort(key=lambda p: p[0] + p[1])
    return np.array(c[0][:2])


# ---------------------------------------------------------------- 校正

def calibrate(verbose=True):
    """ORIGIN と、そこから右へ SPAN・下へ SPAN の 3 点を映像で測り、単位 → 映像 px の対応を作る。"""
    # 1) ポインターを画面の中ほどへ置いて基準の絵を撮る
    corner()
    move_slow(200, 300)
    time.sleep(SETTLE)
    park = shot()
    roi = screen_roi(park) if source() == "camera" else (0, 0, park.shape[1], park.shape[0])
    if verbose:
        print(f"iPhone の画面 (映像上) = {roi}")
    # 2) 基準点へ
    go_origin()
    time.sleep(SETTLE)
    f0 = shot()
    p0 = find_new(park, f0, pick="top_left", roi=roi)
    # 3) 右へ
    move_slow(SPAN, 0)
    time.sleep(SETTLE)
    f1 = shot()
    px = find_new(f0, f1, old_xy=p0, roi=roi)
    # 4) 下へ (右から左下へ戻る形)
    move_slow(-SPAN, SPAN)
    time.sleep(SETTLE)
    f2 = shot()
    py = find_new(f1, f2, old_xy=px, roi=roi)

    if p0 is None or px is None or py is None:
        raise SystemExit(f"ポインターが映像で見つかりません: origin={p0} right={px} down={py}\n"
                         "iPhone で設定アプリのトップなど、明るくて単純な画面を開いてから、やり直してください\n"
                         "(ホーム画面は不可。ポインターが乗ったアイコンやウィジェットが大きくなり、取り違える)")

    A = np.column_stack([(px - p0) / SPAN, (py - p0) / SPAN])  # 単位 → px
    calib = {"origin_units": list(ORIGIN), "origin_px": p0.tolist(), "A": A.tolist(), "roi": list(roi) if roi else None,
             "image_size": [f0.shape[1], f0.shape[0]], "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    OUT.mkdir(exist_ok=True)
    CALIB.write_text(json.dumps(calib, indent=2), encoding="utf-8")

    # 確かめ用の絵: 3 点に印
    vis = f2.copy()
    if roi:
        x, y, w, h = roi
        cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 200, 255), 2)
    for p, col in ((p0, (0, 0, 255)), (px, (0, 200, 0)), (py, (255, 0, 0))):
        cv2.circle(vis, tuple(int(v) for v in p), 14, col, 3)
    cv2.imwrite(str(OUT / "calibration.png"), vis)

    if verbose:
        print(f"origin px = {p0.round(1)}")
        print(f"right {SPAN} -> {(px - p0).round(1)} px, down {SPAN} -> {(py - p0).round(1)} px")
        print(f"1 単位 = 横 {np.linalg.norm(A[:, 0]):.3f} px, 縦 {np.linalg.norm(A[:, 1]):.3f} px")
        print(f"保存: {CALIB}")
    return calib


def load_calib():
    if not CALIB.exists():
        raise SystemExit("先に calibrate を流してください")
    c = json.loads(CALIB.read_text(encoding="utf-8"))
    return np.array(c["origin_px"]), np.array(c["A"]), c.get("roi")


# ---------------------------------------------------------------- 狙う

def point(x, y, corrections=2, tol=4.0, max_fix=45.0, verbose=True):
    """映像上の (x, y) へポインターを動かす。動かしたあと映像で位置を測り、ずれを直す。"""
    p0, A, roi = load_calib()
    Ainv = np.linalg.inv(A)
    target = np.array([x, y], float)

    go_origin()
    time.sleep(SETTLE)
    ref = shot()
    cur = p0.copy()          # ポインターの映像上の位置 (の見込み)

    du = Ainv @ (target - cur)
    move_slow(*du)
    # 校正の見込みは 10 px ほどの誤差で当たるので、見込みの近くだけを探す。
    # 遠くの「変わった所」(アニメーションなど) をポインターと取り違えないため。
    expect = target.copy()
    for attempt in range(corrections + 1):
        time.sleep(SETTLE)
        frame = shot()
        found = find_new(ref, frame, old_xy=p0, roi=roi, expect=expect)
        if found is None:
            if verbose:
                print(f"  [{attempt}] 見込みの近くにポインターが見えません (ボタンに吸いついたかも)。見込みを信じて進みます")
            break
        err = target - found
        if np.hypot(*err) > max_fix:
            if verbose:
                print(f"  [{attempt}] ずれ {err.round(1)} px は大きすぎるので、取り違えとみて直しません")
            break
        if verbose:
            print(f"  [{attempt}] いま {found.round(1)} / ねらい {target} / ずれ {err.round(1)} px")
        if np.hypot(*err) <= tol or attempt == corrections:
            break
        du = Ainv @ err
        if np.all(np.abs(du) < 1):
            break
        expect = found + A @ np.round(du)
        cur = found  # ref は基準点で撮った絵のまま (ポインターが遠くにあるので比べやすい)
        move_slow(*du)
    return frame


def open_url(url):
    if target() == "android":
        return android.open_url(url)
    # Safari が前にあるとき: ⌘L で URL 欄へ
    key("cmd+l")
    time.sleep(0.6)
    type_text(url)
    key("enter")


def tap(x, y, **kw):
    if target() == "android":
        return android.tap(x, y)
    point(x, y, **kw)
    relay("CLICK")
    time.sleep(SETTLE)


def relay_restart():
    """中継の常駐サービスを止めて起こし直す。iPhone との Bluetooth が切れた (通知が「待機中」) ときに使う。"""
    relay("STOP")
    time.sleep(2)
    adb("shell", "am", "start-foreground-service", "-n", SERVICE, serial=RELAY_SERIAL)
    for _ in range(15):
        time.sleep(1)
        if relay_connected():
            return True
    return False


def _relay_notice():
    return adb("shell", "dumpsys", "notification", "--noredact", serial=RELAY_SERIAL)


def relay_connected():
    return "接続中" in _relay_notice()


def relay_keyboard(on=None):
    """中継がキーボードも名乗っているか。on を渡すと切り替える (iPhone は数秒切れて、つながり直す)。

    既定はマウスだけ。キーボードも名乗ると、iPhone は画面のキーボードを出さなくなる。"""
    if on is None:
        return "マウス + キーボード" in _relay_notice()
    relay("KEYBOARD", on=bool(on))
    for _ in range(15):
        time.sleep(1)
        n = _relay_notice()
        if "接続中" in n and (("マウス + キーボード" in n) == bool(on)):
            return True
    return False


# ---------------------------------------------------------------- Android (adb で直接)

class android:
    """Android 端末を adb で直接動かす。座標はスクリーンショットの px そのまま (校正いらない)。"""

    KEYCODES = {"enter": 66, "esc": 111, "back": 4, "home": 3, "tab": 61, "backspace": 67,
                "space": 62, "up": 19, "down": 20, "left": 21, "right": 22}

    @staticmethod
    def sh(*args, binary=False):
        return adb("shell", *args, binary=binary, serial=ANDROID_SERIAL) if not binary else \
            adb("exec-out", *args, binary=True, serial=ANDROID_SERIAL)

    @staticmethod
    def shot():
        png = android.sh("screencap", "-p", binary=True)
        return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)

    @staticmethod
    def tap(x, y):
        android.sh("input", "tap", str(int(round(x))), str(int(round(y))))
        time.sleep(0.3)

    @staticmethod
    def key(combo):
        k = combo.lower().split("+")[-1]
        if k not in android.KEYCODES:
            raise SystemExit(f"Android では使えないキー: {combo}")
        android.sh("input", "keyevent", str(android.KEYCODES[k]))

    @staticmethod
    def type_text(text):
        # input text は空白を %s で表す。向こうの sh に渡すので ' で囲む
        t = text.replace("%", "\\%").replace(" ", "%s").replace("'", "'\\''")
        android.sh("input", "text", f"'{t}'")
        time.sleep(0.3)

    @staticmethod
    def open_url(url):
        android.sh("am", "start", "-a", "android.intent.action.VIEW", "-d", f"'{url}'")


# ---------------------------------------------------------------- CLI

def main(argv):
    if not argv:
        print(__doc__)
        return
    cmd, rest = argv[0], argv[1:]
    if cmd == "shot":
        out = Path(rest[0]) if rest else OUT / "shot.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(cv2.imencode(out.suffix or ".png", shot())[1].tobytes())
        print(out)
    elif cmd == "calibrate":
        calibrate()
    elif cmd == "point":
        point(float(rest[0]), float(rest[1]))
    elif cmd == "tap":
        tap(float(rest[0]), float(rest[1]))
    elif cmd == "airplay":
        airplay_stop() if rest and rest[0] == "stop" else airplay_start()
    elif cmd == "source":
        OUT.mkdir(exist_ok=True)
        SOURCE_FILE.write_text(rest[0], encoding="utf-8")
        print(f"画面の見方: {rest[0]}")
    elif cmd == "target":
        OUT.mkdir(exist_ok=True)
        (OUT / "target.txt").write_text(rest[0], encoding="utf-8")
        print(f"操作する端末: {rest[0]}")
    elif cmd == "relay" and rest[:1] == ["keyboard"]:
        if len(rest) < 2:
            print("マウス + キーボード" if relay_keyboard() else "マウスのみ")
        else:
            on = rest[1] == "on"
            ok = relay_keyboard(on)
            print(("マウス + キーボード" if on else "マウスのみ") + (" に切り替えて、つながりました" if ok else " に切り替えましたが、つながっていません"))
    elif cmd == "relay":
        print("接続中" if relay_restart() else "つながりません (iPhone の Bluetooth を確認)")
    elif cmd == "key":
        key(rest[0])
    elif cmd == "type":
        type_text(" ".join(rest))
    elif cmd == "open":
        open_url(rest[0])
    elif cmd == "corner":
        corner()
    elif cmd == "click":
        relay("CLICK")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
