
import requests
import json

def test_wattpad_api(story_id):
    url = f"https://www.wattpad.com/api/v3/stories/{story_id}"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36'
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            print(f"--- Wattpad API V3 Result ({story_id}) ---")
            print(f"Title: {data.get('title')}")
            print(f"Reads (readCount): {data.get('readCount')}")
            print(f"Votes (voteCount): {data.get('voteCount')}")
            print(f"Comments (commentCount): {data.get('commentCount')}")
            print(f"Parts (numParts): {data.get('numParts')}")
        else:
            print(f"API Error: {resp.status_code}")
    except Exception as e:
        print(f"Request Exception: {e}")

if __name__ == "__main__":
    # 使用一个样本 ID: 349479361 (The Beast and I)
    test_wattpad_api("349479361")
