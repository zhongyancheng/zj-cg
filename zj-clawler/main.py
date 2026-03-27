# -*- coding: utf-8 -*-
import requests
import json
import time
import hashlib
import hmac
import base64
from datetime import datetime, timedelta
from collections import defaultdict

# ================== 配置 ==================
URL = "https://zfcg.czt.zj.gov.cn/portal/all"

KEYWORDS =  ["可行性","可研","项建","项目建议书","风险评估","咨询评估","资金平衡","投融资","投资决策","绿色建筑","节能评估","专项债","项目申请","前期咨询","新能源","碳达峰","碳排放","超低能耗","EOD","低空经济","近零","ESG","小额"]

WEBHOOK_URL = "https://oapi.dingtalk.com/robot/send?access_token=e87d7549c758d20bdf2e7015ead63ee538a3c95a89ad91eba5c420eada74543e"
SECRET = ""  # 有加签就填

# ================== 工具 ==================
def now_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def get_ts(dt):
    return int(dt.timestamp() * 1000)

def extract_records(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for v in data.values():
            result = extract_records(v)
            if result:
                return result
    return []

def contains_keyword(text):
    return [kw for kw in KEYWORDS if kw in text]

# ================== 钉钉 ==================
def sign_url(url, secret):
    if not secret:
        return url
    timestamp = str(round(time.time() * 1000))
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(secret.encode(), string_to_sign.encode(), digestmod=hashlib.sha256).digest()
    sign = base64.b64encode(hmac_code).decode()
    return url + f"&timestamp={timestamp}&sign={sign}"

def send_md(title, text):
    try:
        url = sign_url(WEBHOOK_URL, SECRET)
        data = {
            "msgtype": "markdown",
            "markdown": {
                "title": title,
                "text": text
            }
        }
        requests.post(url, json=data, timeout=10)
    except Exception as e:
        print("钉钉失败:", e)

def chunk_lines(lines, max_chars=7000, max_items=20):
    batches = []
    cur, cur_len = [], 0

    for line in lines:
        l = len(line)
        if cur and (cur_len + l > max_chars or len(cur) >= max_items):
            batches.append(cur)
            cur, cur_len = [], 0
        cur.append(line)
        cur_len += l

    if cur:
        batches.append(cur)

    return batches

# ================== 主程序 ==================
def main():
    results = []
    stats = defaultdict(int)

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/json;charset=UTF-8"
    }

    # 时间范围
    now = datetime.now()
    today_8 = now.replace(hour=8, minute=0, second=0, microsecond=0)
    yesterday_8 = today_8 - timedelta(days=1)

    ts_begin = get_ts(yesterday_8)
    ts_end = get_ts(today_8)

    print(f"抓取时间段：{yesterday_8} ~ {today_8}")

    # 翻页
    for page in range(1, 6):
        payload = {
            "keyword": "",
            "publishDateBegin": ts_begin,
            "publishDateEnd": ts_end,
            "pageNo": page,
            "pageSize": 15,
            "isTitleSearch": 0,
            "order": "desc"
        }

        try:
            res = requests.post(URL, headers=headers, json=payload, timeout=10)
            data = res.json()
        except Exception as e:
            print("❌ 请求失败：", e)
            continue

        records = extract_records(data)
        print(f"📄 第{page}页：{len(records)}条")

        if not records:
            break

        for item in records:
            title = item.get("title") or item.get("noticeTitle") or ""
            date = item.get("publishTime") or item.get("pubDate") or ""
            url = item.get("url") or item.get("link") or ""

            content = (
                item.get("content") or
                item.get("summary") or
                item.get("remark") or
                ""
            )

            text = title + content
            matched = contains_keyword(text)

            if not matched:
                continue

            for m in matched:
                stats[m] += 1

            results.append({
                "title": title.strip(),
                "date": date,
                "url": url,
                "kw": ",".join(matched)
            })

            print(f"✅ {title}")

    # 去重
    unique = {}
    for r in results:
        if r["title"] not in unique:
            unique[r["title"]] = r

    final_data = list(unique.values())

    # ================== 钉钉发送 ==================
    lines = [
        f"- [{r['title']}]({r['url']})  \n  时间：{r['date']}  关键词：{r['kw']}"
        for r in final_data
    ]

    header = f"""**浙江政府采购抓取**
时间：{now_time()}
总数：{len(final_data)}
关键词统计：{dict(stats)}

"""

    batches = chunk_lines(lines)

    for i, batch in enumerate(batches, 1):
        text = header + "\n".join(batch)
        title = f"浙江采购 (第{i}/{len(batches)})"
        send_md(title, text)
        time.sleep(1)

    # 保存
    with open("result.json", "w", encoding="utf-8") as f:
        json.dump(final_data, f, ensure_ascii=False, indent=2)

    print(f"\n🎯 最终 {len(final_data)} 条，已推送钉钉")

# ================== 入口 ==================
if __name__ == "__main__":
    main()