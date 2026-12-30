import json
import sys
from pathlib import Path

topics = [
    (
        "会議室の検索",
        "rooms/search",
        "search_rooms",
        "capacity",
        "条件の組み合わせで結果が空になる",
    ),
    ("カレンダー同期", "sync/calendar", "push_events", "cursor", "同じ予定が二重に登録される"),
    ("料金計算", "billing/price", "quote_price", "duration", "深夜料金が日をまたぐと加算されない"),
    ("クーポン", "billing/coupon", "apply_coupon", "discount", "割引後の金額が負になる"),
    ("利用者の権限", "auth/roles", "check_role", "member", "退会した利用者が一覧に残る"),
    ("鍵の発行", "access/keys", "issue_key", "valid_until", "開始前に解錠できてしまう"),
    (
        "清掃の割り当て",
        "ops/cleaning",
        "assign_cleaner",
        "slot",
        "連続した予約の間に清掃が入らない",
    ),
    (
        "利用状況の集計",
        "reports/usage",
        "monthly_usage",
        "occupancy",
        "月末の予約が翌月に数えられる",
    ),
    (
        "問い合わせ対応",
        "support/tickets",
        "open_ticket",
        "priority",
        "返信済みの問い合わせが未対応に戻る",
    ),
    ("備品の管理", "inventory/items", "reserve_item", "stock", "在庫より多く予約できる"),
    ("待ち行列", "booking/waitlist", "promote_waiting", "position", "繰り上げ順が入れ替わる"),
    ("定期予約", "booking/recurring", "expand_series", "interval", "祝日の回が消えずに残る"),
    ("時差の扱い", "core/timezone", "to_local", "offset", "表示時刻が 1 時間ずれる"),
    ("監査ログ", "core/audit", "record_action", "actor", "削除の操作が記録されない"),
    (
        "画像の登録",
        "media/upload",
        "store_photo",
        "size_limit",
        "大きな写真で失敗しても通知されない",
    ),
    ("施設の一覧", "sites/list", "list_sites", "region", "並び順がページごとに変わる"),
]


def code(path, fn, key, n):
    out = [
        f"from dataclasses import dataclass\n\n\n@dataclass\nclass {fn.title().replace('_', '')}Input:\n    {key}: int\n    site_id: str\n    requested_by: str\n"
    ]
    for i, verb in enumerate(["validate", "apply"]):
        out.append(
            f"\ndef {verb}_{fn}(params, repo):\n"
            f'    """{path} の {verb} の段階。"""\n'
            f"    if params.{key} < {i + n % 3}:\n"
            f"        raise ValueError('{key} is too small for {verb}')\n"
            f"    rows = repo.find(site_id=params.site_id, kind='{path}')\n"
            f"    return [row for row in rows if row.{key} >= params.{key}]\n"
        )
    return "".join(out)


rows = []


def user(t):
    rows.append({"role": "user", "text": t, "toolUses": []})


def bot(t, tools=()):
    rows.append({"role": "assistant", "text": t, "toolUses": list(tools)})


def read(path, body):
    return {"tool": "Read", "input": {"file_path": path}, "text": body}


def topic(i, n):
    name, path, fn, key, bug = topics[i]
    user(f"{name}で「{bug}」という報告があります。{path}.py を見て原因を調べてください。")
    bot(f"{path}.py を読みます。", [read(f"src/{path}.py", code(path, fn, key, n))])
    bot(
        f"原因は `apply_{fn}` が `{key}` の境界を含むかどうかを、呼び出し側と違う前提で扱っていることです。"
        f"`validate_{fn}` では下限と同じ値を通していますが、`apply_{fn}` の絞り込みでは利用者が指定した値との比較になっていて、"
        f"{name}の画面から渡る値と意味がそろっていませんでした。\n\n"
        f"直し方は 2 つあります。呼び出し側で値を変換する方法と、`src/{path}.py` の中で条件をそろえる方法です。"
        f"呼び出し側は複数あり、変換を忘れると同じ不具合が再発するので、中でそろえるほうを選びました。\n\n"
        f"境界の値の単体テストを {2 + n % 4} 件足しました。下限と同じ値、下限より 1 小さい値、該当する行がない場合を確かめています。"
        f"{name}の既存のテストも通っています。「{bug}」は、手元の再現手順では起きなくなりました。"
        f"本番のデータで過去に影響を受けた予約があるかは、まだ調べていません。必要なら抽出の手順を用意します。"
    )


user("貸し会議室の予約システムを直していきます。まず仮押さえの扱いを決めたいです。")
bot(
    "仮押さえが残り続けると他の人が予約できないので、時間で自動解放するのがよいです。何分にしますか。"
)
user("17 分にします。")
bot("仮押さえは 17 分で自動解放する、と決めました。`booking/hold.py` の定数に反映します。")
for i in range(8):
    topic(i, i)
user("返金の設定を確認したいです。config/refund.toml を読んでください。")
bot(
    "読みます。",
    [
        read(
            "config/refund.toml",
            '[refund]\nenabled = true\nrefund_deadline_hours = 31\nfee_rate = 0.08\nminimum_fee_yen = 220\n\n[refund.notice]\nchannel = "email"\ntemplate = "refund_accepted"\n',
        )
    ],
)
bot("返金の設定を読みました。期限、手数料率、最低手数料、通知の方法が定義されています。")
for i in range(8, 14):
    topic(i, i)
user("請求書の PDF で日本語が文字化けします。")
bot(
    "原因はフォントの埋め込み漏れです。PDF を作るときに日本語フォントを埋め込むように `billing/invoice.py` を直しました。"
)
user("予約の確認メールが届かないことがあるので、再送を入れてください。")
bot(
    "送信に失敗した場合の再送を `notify/mail.py` に追加しました。間隔は 2 分、8 分、32 分と延ばします。再送の上限は 3 回で、超えたら管理画面に表示します。"
)

questions = {
    "latest": "確認メールの再送は、上限を何回にしましたか？",
    "recent": "請求書の PDF が文字化けした原因は何でしたか？",
    "early": "仮押さえは何分で自動解放すると決めましたか？",
    "file": "返金の設定で、返金の期限は何時間になっていますか？",
    "absent": "本番データベースのバックアップは何時に実行していますか？",
}

Path(sys.argv[1]).write_text(
    "export const rows = "
    + json.dumps(rows, ensure_ascii=False)
    + "\nexport const questions: Record<string, string> = "
    + json.dumps(questions, ensure_ascii=False)
    + "\n"
)
