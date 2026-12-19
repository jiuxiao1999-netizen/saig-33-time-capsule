from . import db
from .config import data_dir
from .poster import render

SAMPLES = (
    ("sunset", "把江边的风寄给你", "橘子汽水",
     "傍晚从汉口江滩走回去的时候，轮渡正好鸣笛。书包很沉，天却轻得像一张橘色的糖纸。",
     "十年后的我，如果又遇上难题，就去江边走一走吧。那天的风，替我们把眼泪吹干了。"),
    ("ginkgo", "等银杏黄了，再见一面", "树下的阿秋",
     "江岸的银杏刚黄，我们把最好看的三片夹进了同一本练习册。放学铃响了很久，谁也没先开口说再见。",
     "要是那时我们住在不同的城市，记得在叶子变黄的第一天，给老朋友寄一张明信片。"),
    ("starlight", "第一颗星亮起以前", "纸船船长",
     "今天终于敢在台上唱完整首歌了。手心全是汗，第一排的朋友一直轻轻跟着我打拍子。",
     "走出礼堂，武汉的夜空刚刚亮起第一颗星。希望十年后的你，也愿意为别人的第一次，坐在第一排。"),
)


def seed(conn):
    for i, (theme, title, author, first, last) in enumerate(SAMPLES, 1):
        cid = f"mk_demo_jiang_an_0{i}"
        path = f"posters/{cid}.png"
        exists = conn.execute("SELECT 1 FROM capsules WHERE capsule_id=?", (cid,)).fetchone()
        if not exists or not (data_dir() / path).is_file():
            (data_dir() / path).write_bytes(render(cid, title, first, theme))
        if exists:
            continue
        stamp = f"2026-10-0{i}T10:00:00+00:00"
        conn.execute("""INSERT INTO capsules
            (capsule_id,title,author_name,content,original_quotes_json,mood_theme,poster_path,
             created_at,unlock_date,passcode_salt,passcode_hash,token_hash,
             visibility,public_consent,public_consent_at,is_demo)
            VALUES (?,?,?,?,?,?,?,?,?,'','','','public',1,?,1)""",
                     (cid, title, author, first + "\n\n" + last, db.dump([first, last]),
                      theme, path, stamp, "2036" + stamp[4:10], stamp))
        db.audit(conn, cid, "demo_public", "系统虚拟示范 · 已获展示授权")
