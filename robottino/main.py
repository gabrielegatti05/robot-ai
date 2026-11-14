import secrets as se
import time
import network
import socket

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

addr = socket.getaddrinfo('0.0.0.0', 80)[0][-1]
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(addr)
s.listen(1)

print("Server in ascolto sulla porta 80...") 