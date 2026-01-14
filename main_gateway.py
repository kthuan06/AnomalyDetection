import network
import espnow
import time
import urequests
import ujson
import machine
import ntptime
import gc

# ================= WIFI =================
SSID = "kthuan"
PASSWORD = "22102210"

def connect_wifi(ssid, password, retries=15):
    ap = network.WLAN(network.AP_IF)
    ap.active(False)

    sta = network.WLAN(network.STA_IF)
    sta.active(True)

    if not sta.isconnected():
        print("Đang kết nối WiFi...")
        sta.connect(ssid, password)

    for _ in range(retries):
        if sta.isconnected():
            print("WiFi connected:", sta.ifconfig())
            return sta
        time.sleep(1)

    print("Không thể kết nối WiFi, reset ESP32")
    time.sleep(2)
    machine.reset()

wlan = connect_wifi(SSID, PASSWORD)

sta = network.WLAN(network.STA_IF)
print("GATEWAY MAC:", sta.config('mac'))
print("GATEWAY CHANNEL:", sta.config('channel'))

# ================= NTP =================
TZ_OFFSET = 7 * 3600  # VN

def sync_ntp():
    try:
        ntptime.host = "time.google.com"
        ntptime.settime()
        print("Đồng bộ NTP thành công")
    except:
        print("Lỗi đồng bộ NTP")

sync_ntp()

def get_time_string():
    t = time.localtime(time.time() + TZ_OFFSET)
    return "{:04}-{:02}-{:02} {:02}:{:02}:{:02}".format(
        t[0], t[1], t[2], t[3], t[4], t[5]
    )

# ================= ESP-NOW =================
e = espnow.ESPNow()
e.active(True)

nodes_mac = [
    b'\xA0\xB7\x65\xDD\x82\x7C',  # Node1
]

for mac in nodes_mac:
    try:
        e.add_peer(mac)
    except:
        pass

# ================= FIREBASE =================
BASE_URL = "https://wsnproject-104c5-default-rtdb.firebaseio.com"

REALTIME_URL = BASE_URL + "/realtime"
DANGER_URL   = BASE_URL + "/danger_logs.json"

def send_realtime(node, data):
    try:
        url = REALTIME_URL + "/" + node + ".json"
        res = urequests.put(url, data=ujson.dumps(data))
        res.close()
    except Exception as e:
        print("Lỗi realtime:", e)
    gc.collect()

def send_danger(data):
    try:
        res = urequests.post(DANGER_URL, data=ujson.dumps(data))
        res.close()
    except Exception as e:
        print("Lỗi danger log:", e)
    gc.collect()

# ================= ACK =================
ACK_MSG = "ACK"

# ================= MAIN LOOP =================
while True:

    # Kiểm tra WiFi
    if not wlan.isconnected():
        print("WiFi mất, reconnect...")
        wlan = connect_wifi(SSID, PASSWORD)
        sync_ntp()

    res = e.recv()
    if res:
        host, msg = res
        print("RAW:", host, msg)

        try:
            parts = msg.decode().split(",")
            if len(parts) != 4:
                print("Dữ liệu không hợp lệ")
            else:
                node_name  = parts[0].strip().upper()
                temp       = float(parts[1])
                hum        = float(parts[2])
                gas_status = parts[3].strip().lower()
                time_str   = get_time_string()

                print("[{}] {} | {}C | {}% | {}".format(
                    time_str, node_name, temp, hum, gas_status
                ))

                # ===== REALTIME (luôn cập nhật) =====
                realtime_data = {
                    "temp": temp,
                    "hum": hum,
                    "gas_status": gas_status,
                    "time": time_str
                }
                send_realtime(node_name, realtime_data)

                # ===== DANGER LOG (chỉ khi danger) =====
                if gas_status == "danger":
                    print("⚠ GAS DANGER → lưu lịch sử")
                    danger_data = {
                        "node": node_name,
                        "temp": temp,
                        "hum": hum,
                        "gas_status": gas_status,
                        "time": time_str
                    }
                    send_danger(danger_data)

        except Exception as err:
            print("Lỗi xử lý:", err)

        # Gửi ACK
        try:
            e.send(host, ACK_MSG, True)
        except:
            pass

    time.sleep(0.05)

