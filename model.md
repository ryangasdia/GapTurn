# Thermal model and assumptions

The two numbers I want are the joint conductances at fixed gaps. Inferring bulk conductivity from them would require more information about the contacts.

## Heat path

For area $A$, free thickness $t$, and installed gap $g$, define the compressed thickness $d=\min(g,t)$ and strain $u=\max(0,1-g/t)$. I used an exponential for the sum of the two contact resistances. It's a convenient way of making a saturating curve. Its parameters are assumptions.

$$
G(g) = \frac{A}{d/k + r_0 + r_1 \exp(-u/s) + \max(g-t,0)/k_{air}}
$$

All terms in the denominator have units of m² K/W. The sample is 12 mm square. Free thickness and gap enter the Python interface in mm and are converted to meters. A nonzero clearance is treated as a uniform layer of stagnant air with $k_{air}=0.026$ W/(m K). Partial contact would require a different geometry.

| Hypothetical pad | Thickness (mm) | k (W/m K) | r₀ (10⁻⁶ m² K/W) | r₁ (10⁻⁶ m² K/W) | s |
|---|---:|---:|---:|---:|---:|
| F6 | 1.53 | 6.0 | 40 | 1,250 | 0.0875 |
| F6 control | 1.53 | 6.0 | 40 | 250 | 0.0875 |
| S3 | 1.53 | 3.2 | 60 | 170 | 0.0650 |
| H6 | 1.36 | 6.0 | 60 | 240 | 0.0650 |

At 1.40 mm, H6 leaves 40 µm of air. That contributes about 0.00154 m² K/W, compared with 0.000227 m² K/W in the pad itself. This is the case where simply measuring thickness would already tell me a lot.

## From the curve to a conductance

Each copper block has $C=\rho_m c_p V$ with density 8,910 kg/m³ and specific heat 385 J/(kg K). If each block loses heat to ambient at the same rate per kelvin $h$, subtracting the two energy balances gives

$$
C\frac{d(T_h-T_c)}{dt}=-(2G_{total}+h)(T_h-T_c).
$$

Both blocks change temperature. That's where the factor of two comes from. The fit uses the temperature difference from 8 to 80 s. For each candidate rate, I solve for the best amplitude by a dot product. This avoids amplifying late-time noise by taking a logarithm.

The blank includes whatever heat goes through the shims, fixture, and surrounding air. It also includes the air in the center that the sample displaces. With matched losses in the two trials,

$$
\widehat{G} = \frac C2 (\lambda_{pad}-\lambda_{empty})+\frac{A k_{air}}{g}.
$$

For a positive constant factor per lane, the A ratio contains the gain factor $b/a$ and the B ratio contains $a/b$. Their geometric mean cancels these factors. That argument applies to factors on the **estimated conductances**. A constant gain on a raw temperature difference would already be absorbed by the fitted amplitude. Additive errors, imperfect blanks, probe drift and sample reseating can survive either correction.

## How the synthetic data were made

In [thermal.py](../gapturn/thermal.py) the forward model retains heat storage in ten cells across the pad, using an assumed volumetric heat capacity of 1.8 MJ/(m³ K). The block on top starts warm. All other nodes start at ambient. A generalized eigensolve gives the time dependence of each mode. A first-order sensor response is applied before adding noise. The inverse fit uses just one exponential, so its assumptions can be tested against a more detailed signal.

The approximate parallel paths outside the 144 mm² sample are 36 mm² of PET stops, 305 mm² of card plus air in series and 140 mm² of open air. The assumed conductivities are 0.19 W/(m K) for the stops and 0.20 for the card. I added 0.001 W/K for unmodeled coupling. I ignored heat storage in the guide, lateral expansion, creep, force limits and coupling between lanes.

| Random input | Distribution |
|---|---|
| Lot thickness | Gaussian scatter of 24 µm around nominal |
| Local coupon thickness and gap seating | Gaussian scatter of 8 and 3 µm respectively |
| Stop height | Gaussian scatter of 8 µm, held fixed for all four runs |
| Heat capacity | Nominal times 0.978 on the left or 1.022 on the right, with 0.4% Gaussian scatter by lane |
| Bulk k, contact term and parallel path | Lognormal factors with log standard deviations of 0.04, 0.12 and 0.045 |
| Initial temperature difference and delay | Uniform over 9–13 K and 1–9 s |
| Probe lag | Uniform over 0.35–1.35 s, shared by the two probes in a lane for one run |
| Block losses | 0.018 ± 0.002 W/K, Gaussian with a floor of 0.003 W/K |
| Channel gain and offset | Fixed per experiment with Gaussian scatter of 0.2% and 0.015 K |
| Reading noise | Independent Gaussian noise with standard deviation 0.018 K |

The sample CSVs use 4 Hz. The Monte Carlo trials use 1 Hz. The study uses one random stream in the order H6, S3, F6, with a separate 4 Hz example before each batch. Varying the count changes the later draws. Compare like counts and seeds for exact repeats.

## Equal-budget control

The [study](../gapturn/study.py) clones the random generator before each replicate. One copy simulates A then B. The other simulates A twice. Both copies therefore get the same thickness variation, instrument properties and noise draws. For the fixed control, the program relabels the channels in the second run to maintain the fitter's column convention. Each approach uses two loaded and two empty runs.

I score the absolute difference between estimated retention and the ideal ratio of that lot at nominal gaps, with the lot's own free thickness. These are medians over 1,000 virtual lots per material, seed 271828.

| Pad | A only | A then A | A then B |
|---|---:|---:|---:|
| F6 | 0.0287 | 0.0247 | 0.0215 |
| S3 | 0.0386 | 0.0334 | 0.0221 |
| H6 | 0.0190 | 0.0158 | 0.0157 |

For H6, reversing the card barely changes the error. A small change in clearance is a large fraction of its remaining air layer. The geometric mean cannot remove that uncertainty.

## Independent check on the copper

[spreading.py](../gapturn/spreading.py) uses a 3D finite-volume grid on one quarter of one block. Reflection across the two lateral symmetry planes gives zero normal heat flux. In the antisymmetric mode the other block has equal and opposite temperature deviations. The joint's center plane is therefore at zero deviation. A patch cell with face area $A_f$ sees conductance

$$
G_f = \frac{A_f}{A/(2 G) + \Delta z/(2 k_{Cu})}.
$$

I use the slowest mode to estimate $G_{app}=C\lambda_1/2$. The model isolates the effect of spreading from a small contact into the copper. It leaves out external losses, probe lag and pad heat storage. It is a separate check, so the Monte Carlo results have no 3D correction applied.

## Reading

- [ASTM D5470](https://store.astm.org/d5470-17r24.html) describes a steady-state approach and the distinction between bulk and contact resistance. GapTurn uses transient cooling.
- [A transient technique for measuring the thermal conductivity of non-metals](https://doi.org/10.1016/S0894-1777%2801%2900090-5) discusses a copper block, temperature decay and calibration.
- [Kempers et al. (2009)](https://doi.org/10.1063/1.3193715) describes an instrument with precise temperature, thickness and force measurements.
- [C11000 copper](https://alloys.copper.org/alloy/C11000) is the reference for the rounded block properties.
