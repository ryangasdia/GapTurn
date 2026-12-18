"""MicroPython on a Raspberry Pi Pico. Send GO followed by a newline over USB."""

import time
from machine import I2C, Pin

ADDRESS = 0x48
bus = I2C(0, sda=Pin(4), scl=Pin(5), freq=100000)


def read_register(register):
    data = bus.readfrom_mem(ADDRESS, register, 2)
    return data[0] * 256 + data[1]


def single(channel):
    # ADS1115, single shot, +/-4.096 V, 128 samples/s, comparator disabled.
    # MUX settings 100 through 111 select the four inputs relative to ground.
    config = 0x8383 | ((4 + channel) << 12)
    bus.writeto_mem(ADDRESS, 1, bytes([config >> 8, config & 255]))
    start = time.ticks_ms()
    time.sleep_ms(6)
    while not read_register(1) & 0x8000:
        if time.ticks_diff(time.ticks_ms(), start) > 30:
            raise OSError("ADC timeout")
        time.sleep_ms(1)

    code = read_register(0)
    if not 400 <= code <= 25700:
        raise ValueError("Check divider " + str(channel))
    return code


def acquire():
    print("ms,Lh,Lc,Rh,Rc")
    start = time.ticks_ms()
    for frame in range(481):
        wait = frame * 250 - time.ticks_diff(time.ticks_ms(), start)
        if wait > 0:
            time.sleep_ms(wait)
        t = time.ticks_diff(time.ticks_ms(), start)
        codes = [single(ch) for ch in range(4)]
        print("%d,%d,%d,%d,%d" % (t, codes[0], codes[1], codes[2], codes[3]))
    print("END")


if __name__ == "__main__":
    while True:
        if input().strip() == "GO":
            try:
                acquire()
            except Exception as error:
                print("ERROR", error)
