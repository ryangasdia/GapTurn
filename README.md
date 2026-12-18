# Two-gap fixture

The orange insert carries two sets of precision stops. The one-hole end sets the short gap. Rotate it half a turn between runs, keeping the same face up. The thermistors stay attached to their original copper blocks.

![Exploded CAD view of the two clamps, copper blocks, stops and reversible insert](explode.jpg)

This is the proposed build. The CAD has been checked for solid intersections in both positions. I still need to measure how evenly the stops seat under load and how much the two sides heat each other.

## Parts

| Count | Part | Specification |
|---:|---|---|
| 4 | Copper block | C110, 25 × 25 × 10 mm, flat faces |
| 8 | PET stop | 3 × 3 mm, four at 1.10 mm and four at 1.40 mm |
| 4 sets | M4 hardware | Fully threaded 35 mm hex bolt with 7 mm head across flats, 10 mm OD washer, 5 mm tall through nut |
| 1 | Controller | RP2040 Raspberry Pi Pico with a USB data cable |
| 1 | ADC | ADS1115 breakout with 3.3 V I²C pull-ups and supply bypass |
| 4 pairs | Thermistor divider | Insulated 10 kΩ B3950 bead under 2 mm and a 10 kΩ 0.1% resistor |
| 1 set | Printed parts | PETG base, two caps, insert and a separate test gauge |

Allow for leads, a protoboard, insulating thermal adhesive and a micrometer. The [layout sheet](layout.pdf) includes a 50 mm scale check. Print at actual size.

## CAD and printing

The [assembly](cad/assembly.step) includes simplified fasteners and sensor bodies. Leads and electronics are external. All [print meshes](cad/print/) are in millimeters with the flat face on the bed. The two caps print with pockets up. Turn them over for assembly.

For an Ender 3 with a 0.4 mm nozzle I'd start at 0.20 mm layers, four walls and 40% infill. Print the 0.8 mm insert solid in four layers. Check the webs around the stop pockets in the slicer and the underside hex recesses for bridging. Start with `fit_gauge.stl`. It should accept the copper block, M4 shaft and one stop. The stops carry the load. A printed layer height is too crude to set this clearance.

To regenerate the models, run these commands at the repository root in a separate Python 3.12 environment.

```bash
python -m pip install cadquery==2.7.0
python hardware/cad/fixture.py
```

The default writes both positions, the individual STEP solids and the STLs to `build/cad/v3/`. Use `--revision 1` for the single clamp or `--revision 2` for the split guides. I kept the split version because a one-piece insert could rock if the two lower tiles sit at different heights.

## Assembly

1. Weigh and match the blocks within each pair. Mount the bead halfway up the outward-facing side of each block with a thin adhesive layer. Keep the wire clear of the contact faces. Seat the bolts from below.
2. Measure each stop. My targets are within 0.01 mm of nominal and at most 0.01 mm difference within each set. Place the four short stops at the one-hole end. Set all undersides flush on a flat surface. If necessary, tack the side walls only. Check for adhesive on the bearing faces.
3. Seat both lower blocks, center the insert and check that every stop sits fully on the copper. The outermost edge of a centered stop is just 0.55 mm inside the block. Confirm alignment again under load.
4. For a loaded run, cut two fresh 12 × 12 mm pieces from the same sheet. Remove release films. Center the pieces in the 16 mm openings. Leave both windows empty for a blank.
5. Fit the upper blocks and caps with the cable openings facing outward. Alternate small turns on the nuts. Check that all stops seat, with gaps within 0.02 mm of the target and at most 0.02 mm spread across the four edges. These are proposed acceptance criteria. Stop if the material holds the blocks apart or bulges into the guide.

![CAD view with upper blocks removed, showing both samples and the stop locations](open.jpg)

## Wiring and capture

Wire with USB disconnected. Use 3.3 V throughout. In each divider the fixed resistor goes to 3V3, the thermistor to ground, and their junction to an ADC input. The [SPICE file](dividers.cir) models just those dividers.

| Pico header | ADS1115 and dividers |
|---|---|
| 36, 3V3 OUT | VDD and four fixed resistor tops |
| 38, GND | GND, ADDR and thermistor returns |
| 6, GP4 | SDA |
| 7, GP5 | SCL |

Connect A0, A1, A2 and A3 to left warm, left cool, right warm and right cool respectively. ADDR low selects 0x48. At 25 °C the expected reading is about 13,200 counts. Warming a bead should lower the code. The ADC uses an internal reference, so measure the actual 3V3 rail.

Copy [main.py](pico/main.py) onto the Pico running MicroPython. Reset the board and close any other serial client. The host logger requires NumPy and pyserial. Run the commands from the root of the repository. Change the port and the three example readings to match the bench.

```bash
python -m pip install pyserial==3.5
mkdir captures
python hardware/logger.py capture COM4 captures/low.csv
python hardware/logger.py capture COM4 captures/high.csv
python hardware/logger.py calibrate captures/low.csv captures/high.csv 18 37 3.300 captures/cal.json
```

Use two dry isothermal references that bracket the entire experiment. Measure the reference with an independent thermometer. Allow all four sensors to stabilize before each capture. The logger uses the last 30 seconds to fit inverse absolute temperature against the log resistance ratio. Verify the fit at a third temperature and check whether the four probes respond at the same speed.

## Measurement sequence

Each capture lasts 120 s at 4 Hz. Keep the lower tiles near room temperature. Prewarm just the upper blocks on a dry, temperature-controlled reference near 33–35 °C. Use detached samples. The fixture has no electrical heater and no connection to a device under repair. Start acquisition promptly after seating and record the delay for each lane.

```bash
python hardware/logger.py capture COM4 captures/empty_A_raw.csv
python hardware/logger.py convert captures/empty_A_raw.csv captures/cal.json captures/empty_A.csv
```

Repeat for `pad_A`, `empty_B` and `pad_B`, changing both filenames each time. Reset temperatures between runs. Lift the card clear of the posts before turning it from A (tight left) to B (tight right). Use fresh pieces after changing positions. Record all four corner gaps in the [run log](run_log.csv).

```bash
python -m gapturn.fit captures
python -m gapturn.fit captures --window 12 65
```

The default heat capacity is 21.44 J/K per block. For matched blocks use `--capacity LEFT RIGHT`, with each value equal to the pair's mean copper mass in kg times 385 J/(kg K). Inspect the raw readings if changing the fit window shifts the ratio appreciably. The 0.06 K RMS flag is a screening threshold. Repeatability, effective heat capacity and sensor lag still need independent measurement.

[Pico datasheet](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf) · [ADS1115](https://www.ti.com/product/ADS1115) · [MicroPython RP2 reference](https://docs.micropython.org/en/latest/rp2/quickref.html)
