# Continuing an interrupted disk image

[Update instructions](../../TRUENAS.md) · [Test record](../../RUN_23H_R4.md) · [Other workspaces](../run23hr3/README.md)

These Chromium captures use a generated 5 MiB drive and disposable storage. The test pauses the worker at a progress update so both bars can be inspected. The speed shown in this test does not predict physical drive performance.

## 1. Find the original transfer

Look for the original destination. Use **Resume** on that transfer. An unconfirmed release means Xel has not received confirmation that the old reader closed. Keep the original drive connected.

![Stopped image with retained progress and Resume](C-stopped-unconfirmed.png)

## 2. Let Xel check the existing partial

Here, **Saved image data** stays at 40% while the second bar shows 50% of those saved bytes checked. New writes begin after the comparison.

### Dedicated card

![C checking one of two saved MiB with 40 percent of the drive saved](C-checking-saved.png)

### Standard ports

![D+ retaining the full saved prefix during comparison](D-checking-saved.png)
