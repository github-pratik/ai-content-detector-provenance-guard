import urllib.request
import json
import time

BASE_URL = "http://127.0.0.1:5003"

benchmarks = {
    "AI-Generated": "Artificial intelligence represents a transformative paradigm shift in modern society. It is important to note that while the benefits of AI are numerous, it is equally essential to consider the ethical implications. Furthermore, stakeholders across various sectors must collaborate to ensure responsible deployment.",
    
    "Human-Written": "ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it and i was thirsty for like three hours after. my friend got the spicy version and said it was better. probably won't go back unless someone drags me there",
    
    "Formal Human": "The relationship between monetary policy and asset price inflation has been extensively studied in the literature. Central banks face a fundamental tension between their mandate for price stability and the unintended consequences of prolonged low interest rates on equity and real estate valuations.",
    
    "Edited AI": "I've been thinking a lot about remote work lately. There are genuine tradeoffs — flexibility and no commute on one side, isolation and blurred work-life boundaries on the other. Studies show productivity varies widely by individual and role type."
}

def post_request(url, data):
    req = urllib.request.Request(url, data=json.dumps(data).encode('utf-8'), headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8')

def get_request(url):
    try:
        with urllib.request.urlopen(url) as response:
            return response.status, json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8')

print("Starting end-to-end API tests...\n" + "="*50)

# 1. Run Submission Benchmarks
content_ids = {}
for name, text in benchmarks.items():
    print(f"\nSubmitting: {name}")
    status, res = post_request(f"{BASE_URL}/submit", {"text": text, "creator_id": "test-user-99"})
    print(f"HTTP Status: {status}")
    if status == 200:
        print(f"Content ID : {res['content_id']}")
        print(f"Verdict    : {res['attribution']}")
        print(f"Confidence : {res['confidence']}")
        print(f"Label      : {res['label']}")
        content_ids[name] = res['content_id']
    else:
        print(f"Error      : {res}")
    print("-"*50)

# 2. Test Appeals Workflow
if "AI-Generated" in content_ids:
    target_id = content_ids["AI-Generated"]
    print(f"\nSubmitting Appeal for {target_id}...")
    appeal_payload = {
        "content_id": target_id,
        "creator_reasoning": "I wrote this content manually. I am a native speaker and I used formal structure deliberately."
    }
    status, res = post_request(f"{BASE_URL}/appeal", appeal_payload)
    print(f"HTTP Status: {status}")
    print(f"Response   : {res}")
    print("-"*50)

# 3. Test Retrieve Audit Logs
print("\nFetching Audit Logs...")
status, res = get_request(f"{BASE_URL}/log")
print(f"HTTP Status: {status}")
print(f"Total Entries logged: {len(res.get('entries', []))}")
if len(res.get('entries', [])) > 0:
    print("Latest entry detail:")
    print(json.dumps(res['entries'][0], indent=2))
print("-"*50)

# 4. Test Rate Limiting
print("\nTesting Rate Limiting (sending 12 rapid requests to /submit)...")
for i in range(12):
    status, res = post_request(f"{BASE_URL}/submit", {
        "text": f"This is rate limit check payload number {i}",
        "creator_id": "rate-tester"
    })
    print(f"Request {i+1:02d} -> HTTP Status: {status}")
    if status == 429:
        print(f"Triggered 429: {res}")
print("-"*50)
