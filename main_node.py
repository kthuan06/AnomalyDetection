import network
import espnow
from machine import Pin, I2C
import dht
import time
from i2c_lcd import I2cLcd

# ===== CẤU HÌNH =====
SSID = "kthuan"
PASSWORD = "22102210"

NODE_NAME = "Node1"

gateway_mac = b'\x14\x2B\x2F\xC1\x38\xD4'

# ===== WIFI ĐỂ ĐỒNG BỘ CHANNEL VỚI GATEWAY =====
def connect_wifi_for_channel(ssid, password, retries=15):
    ap = network.WLAN(network.AP_IF)
    ap.active(False)

    sta = network.WLAN(network.STA_IF)
    sta.active(True)

    if not sta.isconnected():
        print("Node đang kết nối WiFi để đồng bộ channel...")
        sta.connect(ssid, password)

    for _ in range(retries):
        if sta.isconnected():
            print("NODE WiFi OK:", sta.ifconfig(), "| CHANNEL:", sta.config('channel'))
            return sta
        time.sleep(1)

    print("NODE KHÔNG kết nối được WiFi → CÓ THỂ LỆCH CHANNEL!")
    return sta

sta = connect_wifi_for_channel(SSID, PASSWORD)

# ===== PHẦN CỨNG =====
i2c = I2C(0, scl=Pin(27), sda=Pin(13), freq=100000)
lcd = I2cLcd(i2c, 0x27, 2, 16)
lcd.clear()

dht_sensor = dht.DHT11(Pin(15))
mq2 = Pin(35, Pin.IN)       # 0 = danger, 1 = normal


led_alert = Pin(4, Pin.OUT)

# ===== ESP-NOW =====
w0 = network.WLAN(network.STA_IF)
e = espnow.ESPNow()
e.active(True)
e.add_peer(gateway_mac)

# ===== HÀM HỖ TRỢ =====
def safe_read_dht():
    for _ in range(3):
        try:
            dht_sensor.measure()
            return dht_sensor.temperature(), dht_sensor.humidity()
        except:
            time.sleep(1)
    return None, None

def show_lcd(t, h, gas_status):
    if t is None or h is None:
        line1 = "T:--C H:--%   "
    else:
        line1 = "T:{:>2}C H:{:>2}%   ".format(int(t), int(h))

    line2 = "GAS:DANGER      " if gas_status == "danger" else "GAS:NORMAL      "

    lcd.move_to(0, 0)
    lcd.putstr(line1[:16])
    lcd.move_to(0, 1)
    lcd.putstr(line2[:16])

def check_alarm_auto(gas_status):
    if gas_status == "danger":
        
        led_alert.on()
    else:
     
        led_alert.off()

def send_data_with_espnow_ack(t, h, gas_status):
    """
    Chỉ dùng ACK mức ESP-NOW: e.send(..., True)
    Nếu gửi OK -> coi như đã ACK.
    """
    msg = "{},{},{},{}".format(NODE_NAME, t, h, gas_status)
    try:
        e.send(gateway_mac, msg, True)  # True = chờ ACK radio
        print("ESP-NOW gửi OK (ACK radio):", msg)
        return True
    except OSError as err:
        print("ESP-NOW gửi lỗi (không ACK radio):", err)
        return False

# ===== LOOP =====
while True:
    temp, hum = safe_read_dht()
    gas_status = "danger" if mq2.value() == 0 else "normal"

    print("NODE đo xong → Temp:", temp, "Hum:", hum, "Gas:", gas_status)

    show_lcd(temp, hum, gas_status)
    check_alarm_auto(gas_status)

    t_send = temp if temp is not None else -1
    h_send = hum if hum is not None else -1

    # Gửi, nếu lỗi thì retry sau 1s (không chờ ACK text nữa)
    while True:
        if send_data_with_espnow_ack(t_send, h_send, gas_status):
            break
        time.sleep(1)

    time.sleep(2)

