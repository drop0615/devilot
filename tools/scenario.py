"""手順ファイル (YAML) を流し、スクリーンショット付きの結果を残す。

  python tools/scenario.py scenarios/example-open-page.yaml

手順ファイルの形:

  name: サイトを開く
  steps:
    - shot: はじめ                     # 撮って結果に残す (名前つき)
    - tap: [233, 1000]                 # 映像上の (x, y) を押す
    - tap: {image: templates/safari.png}  # 映像の中から絵を探して、その真ん中を押す
    - tap: {image: templates/x.png, optional: true}  # あれば押す。なければ飛ばす
    - key: cmd+l                       # キー (enter, esc, tab, cmd+l など)
    - type: https://example.com        # 文字を打つ (英数字と記号)
    - open_url: https://example.com    # iPhone: Safari が前にあるとき ⌘L → 打つ → Enter / Android: ブラウザで開く
    - wait: 2                          # 秒
    - wait_stable: 10                  # 画面が落ち着くまで待つ (最大秒)
    - expect_image: templates/x.png    # その絵が映っているか確かめる (なければ失敗)
    - wait_image: {image: templates/x.png, timeout: 30}       # その絵が出るまで待つ
    - wait_image_gone: {image: templates/x.png, timeout: 60}  # その絵が消えるまで待つ (読み込み中の表示など)

結果: out/runs/<日時>/report.html (と result.json、各スクリーンショット)
"""

import html
import json
import sys
import time
import traceback
from pathlib import Path

import cv2
import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import devilot as d  # noqa: E402

MATCH_MIN = 0.75  # 絵探しの一致度 (0..1) がこれ以上なら「ある」。端末でフォントや絵文字の描き方が違うので少し甘め
                  # 手順ごとに {image: ..., min: 0.85} で変えられる


TEMPLATE_W = 608  # 絵 (テンプレート) を切り抜いた映像の幅 (iPhone の AirPlay 映像)


def find_image(frame, template_path, base):
    """映像の中から絵を探す。端末で画面の大きさが違うので、大きさを変えながら探す。

    戻り値: (一致度 0..1, 元の映像での中心 (x, y))
    """
    p = (base / template_path).resolve()
    tpl = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_COLOR) if p.exists() else None
    if tpl is None:
        raise RuntimeError(f"絵が読めません: {template_path}")
    # 映像を基準の幅にそろえてから探す
    k = TEMPLATE_W / frame.shape[1]
    f = cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if abs(k - 1) > 1e-3 else frame
    scales = [1.0] + [round(x, 2) for x in np.arange(0.6, 1.45, 0.04) if abs(x - 1.0) > 0.02]
    best = (-1.0, None, None)
    for sc in scales:
        t = tpl if sc == 1.0 else cv2.resize(tpl, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
        if t.shape[0] >= f.shape[0] or t.shape[1] >= f.shape[1]:
            continue
        r = cv2.matchTemplate(f, t, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(r)
        if score > best[0]:
            best = (score, loc, t.shape[:2])
        if sc == 1.0 and score >= 0.95:  # 同じ端末ならすぐ見つかる
            break
    score, loc, (h, w) = best
    return score, ((loc[0] + w / 2) / k, (loc[1] + h / 2) / k)


def img_arg(arg):
    """手順の引数から (絵のパス, 一致度の下限) を取り出す。"""
    if isinstance(arg, dict):
        return arg["image"], float(arg.get("min", MATCH_MIN))
    return arg, MATCH_MIN


def wait_stable(timeout, still=1.0, thresh=2.0):
    """コマどうしの差 (平均) が thresh 未満の状態が still 秒続くまで待つ。落ち着いたら True。"""
    end = time.time() + timeout
    prev = None
    since = None
    while time.time() < end:
        f = cv2.resize(cv2.cvtColor(d.shot(), cv2.COLOR_BGR2GRAY), (152, 270)).astype(np.int16)
        if prev is not None and np.abs(f - prev).mean() < thresh:
            since = since or time.time()
            if time.time() - since >= still:
                return True
        else:
            since = None
        prev = f
        time.sleep(0.25)
    return False


def run(path):
    path = Path(path)
    base = path.parent
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    run_dir = d.OUT / "runs" / time.strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)

    results = []
    ok_all = True
    t_start = time.time()
    for i, step in enumerate(spec["steps"], 1):
        (kind, arg), = step.items()
        rec = {"no": i, "kind": kind, "arg": arg, "ok": True, "note": "", "shot": None}
        t0 = time.time()
        try:
            if kind == "shot":
                pass  # 撮るのは下で必ずやる
            elif kind == "tap":
                if isinstance(arg, dict) and "image" in arg:
                    img, mn = img_arg(arg)
                    score, (x, y) = find_image(d.shot(), img, base)
                    rec["note"] = f"一致度 {score:.2f} @ ({x:.0f}, {y:.0f})"
                    if score < mn:
                        if arg.get("optional"):
                            rec["note"] = f"無かったので押さずに進む (一致度 {score:.2f})"
                            x = None
                        else:
                            raise RuntimeError(f"絵が見つかりません ({rec['note']})")
                else:
                    x, y = arg
                if x is not None:
                    d.tap(x, y, verbose=False)
            elif kind == "key":
                d.key(arg)
            elif kind == "type":
                d.type_text(str(arg))
            elif kind == "open_url":
                d.open_url(str(arg))
            elif kind == "wait":
                time.sleep(float(arg))
            elif kind == "wait_stable":
                settled = wait_stable(float(arg))
                rec["note"] = "落ち着いた" if settled else f"{arg} 秒たっても動いている (先へ進む)"
            elif kind in ("wait_image", "wait_image_gone"):
                want = kind == "wait_image"
                end = time.time() + float(arg.get("timeout", 30))
                while True:
                    img, mn = img_arg(arg)
                    score, _ = find_image(d.shot(), img, base)
                    if (score >= mn) == want:
                        rec["note"] = f"一致度 {score:.2f}"
                        break
                    if time.time() > end:
                        raise RuntimeError(f"{arg.get('timeout', 30)} 秒待っても{'出ません' if want else '消えません'} (一致度 {score:.2f})")
                    time.sleep(0.5)
            elif kind == "expect_image":
                img, mn = img_arg(arg)
                score, (x, y) = find_image(d.shot(), img, base)
                rec["note"] = f"一致度 {score:.2f} @ ({x:.0f}, {y:.0f})"
                if score < mn:
                    raise RuntimeError(f"映っていません ({rec['note']})")
            else:
                raise RuntimeError(f"知らない手順: {kind}")
        except SystemExit as e:
            rec["ok"], rec["note"] = False, str(e)
        except Exception as e:  # 1 つ失敗したら、そこで止める
            rec["ok"], rec["note"] = False, f"{e}"
            traceback.print_exc()

        # 毎手順、終わったあとの画面を残す
        try:
            name = f"{i:02d}-{kind}" + (f"-{arg}" if kind == "shot" else "")
            fn = "".join(c if c.isalnum() or c in "-_" else "_" for c in name) + ".jpg"
            # cv2.imwrite は Windows で日本語のパスを扱えないので、メモリで JPEG にして書く
            (run_dir / fn).write_bytes(cv2.imencode(".jpg", d.shot(), [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes())
            rec["shot"] = fn
        except BaseException as e:
            rec["note"] += f" / 撮影失敗: {e}"
        rec["sec"] = round(time.time() - t0, 2)
        results.append(rec)
        mark = "OK " if rec["ok"] else "NG "
        print(f"{mark} {i:02d} {kind}: {arg}  {rec['note']}  ({rec['sec']}s)")
        if not rec["ok"]:
            ok_all = False
            break

    summary = {"name": spec.get("name", path.stem), "file": str(path), "ok": ok_all,
               "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t_start)),
               "sec": round(time.time() - t_start, 1), "steps": results}
    (run_dir / "result.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "report.html").write_text(report_html(summary), encoding="utf-8")
    print(f"\n{'成功' if ok_all else '失敗'}: {run_dir / 'report.html'}")
    return ok_all


def report_html(s):
    rows = []
    for r in s["steps"]:
        arg = html.escape(json.dumps(r["arg"], ensure_ascii=False) if not isinstance(r["arg"], str) else r["arg"])
        img = f'<a href="{r["shot"]}"><img src="{r["shot"]}"></a>' if r["shot"] else ""
        rows.append(f'''<div class="step {'ok' if r['ok'] else 'ng'}">
  <div class="head"><span class="no">{r['no']:02d}</span> <b>{html.escape(r['kind'])}</b> <code>{arg}</code>
  <span class="st">{'OK' if r['ok'] else 'NG'}</span> <span class="sec">{r['sec']}s</span></div>
  <div class="note">{html.escape(r['note'])}</div>{img}</div>''')
    return f'''<!DOCTYPE html><html lang="ja"><meta charset="utf-8">
<title>{html.escape(s['name'])}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:24px;color:#222;background:#fafafa}}
h1{{font-size:20px;margin:0 0 4px}} .meta{{color:#666;margin-bottom:16px}}
.res{{display:inline-block;padding:2px 10px;border-radius:4px;color:#fff;background:{'#1a7f37' if s['ok'] else '#cf222e'}}}
.grid{{display:flex;flex-wrap:wrap;gap:12px}}
.step{{background:#fff;border:1px solid #ddd;border-radius:6px;padding:8px;width:220px}}
.step.ng{{border-color:#cf222e}} .head{{font-size:13px}} .no{{color:#888}}
.st{{float:right;font-weight:bold}} .ok .st{{color:#1a7f37}} .ng .st{{color:#cf222e}}
.sec{{color:#888;font-size:12px}} .note{{font-size:12px;color:#555;min-height:1em;margin:4px 0}}
code{{font-size:12px;word-break:break-all}} img{{width:100%;border:1px solid #eee}}
</style>
<h1>{html.escape(s['name'])}</h1>
<div class="meta"><span class="res">{'成功' if s['ok'] else '失敗'}</span>
 {html.escape(s['started'])} / {s['sec']} 秒 / {html.escape(s['file'])}</div>
<div class="grid">{''.join(rows)}</div></html>'''


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    sys.exit(0 if run(sys.argv[1]) else 1)
