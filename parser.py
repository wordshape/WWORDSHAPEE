from bs4 import BeautifulSoup
import json, re
from collections import defaultdict
from texts import STOPWORDS
from utils import clean_text

def parse_html(html:str):
    soup = BeautifulSoup(html, "lxml")
    messages = []
    # telegram export typical structure: div.message > div.from_name, div.text
    for m in soup.select("div.message"):
        from_name = None
        text = None
        fn = m.select_one(".from_name")
        if fn: from_name = fn.get_text(strip=True)
        # text can be nested; get textual content only
        tx = m.select_one(".text")
        if tx: 
            # get text only; replace <br> with spaces
            for br in tx.find_all("br"):
                br.replace_with("\n")
            text = tx.get_text(separator="\n", strip=True)
        if text:
            messages.append((from_name or "Unknown", clean_text(text)))
    return messages

def parse_json(js:str):
    data = json.loads(js)
    msgs = data.get("messages") or data.get("Messages") or []
    messages = []
    for m in msgs:
        if m.get("type") not in ("message","service_message"):
            continue
        if "text" in m:
            t = m["text"]
            if isinstance(t, list):
                # concatenate strings in mixed lists
                parts = []
                for item in t:
                    if isinstance(item, str):
                        parts.append(item)
                    elif isinstance(item, dict) and "text" in item:
                        parts.append(str(item["text"]))
                text = "\n".join(parts).strip()
            else:
                text = str(t).strip()
            if text:
                from_name = m.get("from") or m.get("actor") or "Unknown"
                messages.append((from_name, clean_text(text)))
    return messages

def tokenize_per_author(messages:list[tuple[str,str]]):
    # messages: list of (author, text)
    by_author = defaultdict(list)
    for author, text in messages:
        # simple tokenization: split on non-letters/numbers, keep words len>=2
        tokens = re.findall(r"[A-Za-zА-Яа-яЁё0-9#@_]{2,}", text)
        tokens = [w for w in tokens if w.lower() not in STOPWORDS]
        if tokens:
            by_author[author].extend(tokens)
    return by_author