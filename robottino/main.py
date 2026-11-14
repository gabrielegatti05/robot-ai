import secrets as se
import time
import network

from arduino_alvik import ArduinoAlvik

ssid = se.SSID
password = se.PASSWORD

robottino = ArduinoAlvik()
robottino.begin()
time.sleep(2)

def connect_to_wifi(ssid, password):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.connect(ssid, password)
    
    print("Connessione a Wi-Fi...")
    while not wlan.isconnected():
        pass
    print("Connesso a Wi-Fi!")
    print("Configurazione di rete:", wlan.ifconfig())
    return wlan.ifconfig()[0]