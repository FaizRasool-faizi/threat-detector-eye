import urllib.request

try:
    resp = urllib.request.urlopen("http://192.168.2.104:8090", timeout=3)
    content = resp.read().decode("utf-8", errors="ignore")
    with open("outputs/cam_html.txt", "w", encoding="utf-8") as f:
        f.write(content)
        
    js_resp = urllib.request.urlopen("http://192.168.2.104:8090/login.js", timeout=3)
    js = js_resp.read().decode("utf-8", errors="ignore")
    with open("outputs/cam_login.js", "w", encoding="utf-8") as f:
        f.write(js)
    print("Files saved successfully to outputs/")
except Exception as e:
    print("Error:", e)
