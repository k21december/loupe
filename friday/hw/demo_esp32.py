"""Demo board: ESP32-C3 module + SHT40 temperature/humidity sensor, powered and programmed over USB-C.

  python3 -m friday.hw.demo_esp32        writes into ~/Friday/sensor-demo/hardware/
"""
import os
import sys
from pathlib import Path

from . import pipeline

R, C = "Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0603_1608Metric"
SW = "Button_Switch_SMD:SW_SPST_TL3342"


def part(ref, symbol, footprint, value, pins, x, y, angle=0):
    return {"ref": ref, "symbol": symbol, "footprint": footprint, "value": value,
            "pins": pins, "at": [x, y, angle]}


def spec():
    usb = {**dict.fromkeys(["A1", "A12", "B1", "B12", "S1"], "GND"), **dict.fromkeys(["A4", "A9", "B4", "B9"], "VBUS"),
           "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM"}
    mcu = {"1": "3V3", "2": "EN", "9": "GND", "19": "GND", "13": "USB_DM", "14": "USB_DP", "3": "SDA",
           "4": "SCL", "7": "IO8", "8": "BOOT", "16": "IO2"}
    res = lambda ref, value, a, b, x, y, angle=0: part(ref, "Device:R", R, value, {"1": a, "2": b}, x, y, angle)
    cap = lambda ref, value, a, x, y, angle=90: part(ref, "Device:C", C, value, {"1": a, "2": "GND"}, x, y, angle)
    button = lambda ref, value, a, x, y: part(ref, "Switch:SW_Push", SW, value, {"1": a, "2": "GND"}, x, y)
    return {
        "name": "esp32c3-sht40", "description": "ESP32-C3 sensor board with SHT40, USB-C power and programming",
        "board": {"width": 40, "height": 46},
        "parts": [
            part("U1", "RF_Module:ESP32-C3-WROOM-02", "RF_Module:ESP32-C3-WROOM-02", "ESP32-C3-WROOM-02",
                 mcu, 20, 7.5),
            part("U2", "Regulator_Linear:AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5", "AP2112K-3.3",
                 {"1": "VBUS", "2": "GND", "3": "VBUS", "5": "3V3"}, 11, 32),
            part("U3", "Sensor_Humidity:SHT4x", "Sensor_Humidity:Sensirion_DFN-4_1.5x1.5mm_P0.8mm_SHT4x_NoCentralPad",
                 "SHT40", {"1": "SDA", "2": "SCL", "3": "3V3", "4": "GND"}, 34, 34),
            part("J1", "Connector:USB_C_Receptacle_USB2.0_14P",
                 "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal", "USB-C", usb, 20, 42),
            res("R1", "5.1k", "CC1", "GND", 11.5, 39, 90), res("R2", "5.1k", "CC2", "GND", 28.5, 39, 90),
            res("R3", "10k", "3V3", "EN", 6, 20), res("R4", "10k", "3V3", "IO8", 6, 23),
            res("R5", "10k", "3V3", "IO2", 34, 18.5), res("R6", "4.7k", "3V3", "SDA", 31, 29, 90),
            res("R7", "4.7k", "3V3", "SCL", 35, 29, 90),
            cap("C1", "10uF", "VBUS", 7, 33), cap("C2", "10uF", "3V3", 15, 32),
            cap("C3", "10uF", "3V3", 8, 5.5, 180), cap("C4", "100nF", "3V3", 8, 2.5, 180),
            cap("C5", "1uF", "EN", 11, 23, 0), cap("C6", "100nF", "3V3", 34, 38, 0),
            button("SW1", "RESET", "EN", 7, 27), button("SW2", "BOOT", "BOOT", 31, 23)],
        "power_flags": ["VBUS", "GND"],
        "review_notes": [
            "The module antenna overhangs the top edge; keep metal and your enclosure clear of it.",
            "No ground stitching vias were added; add some near the module and USB.",
            "No ESD protection on USB data or VBUS, and no fuse: add them before using it away from the bench.",
            "USB D+/D- are routed by the autorouter, not as a matched pair; check them.",
            "The SHT40 sits on the same ground pour as the regulator, so it may read warm; consider a slot.",
            "Check the AP2112K's heat at your real Wi-Fi current (5 V in, 3.3 V out)."]}


def main():
    home = Path(os.environ.get("FRIDAY_HOME", "~/Friday")).expanduser()
    report = pipeline.design(spec(), home / "sensor-demo")
    print(report["status"])
    for c in report["checks"]:
        print(("ok  " if c["ok"] else "FAIL"), c["name"], "-", c["detail"])
    print(report["folder"])
    sys.exit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
