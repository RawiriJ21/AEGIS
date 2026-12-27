# Dashboard mockup

How AEGIS could look. **Every share, price, trade and headline is invented.** It reads no journal, no provider and no file, and it changes nothing.

`python mockup/build.py` writes `Main.dc.html`, the page of the canvas in Claude. Layout is in `build.py`, data and behaviour in `logic.js`. `python -m unittest test_dashboard_mockup` runs the page's own program and works out every amount again. It needs `node`, or macOS.

## Rules a real dashboard must keep

1. **Status on every page.** Simulated or real, the age of the prices, the US session and the time in NZ.
2. **Only a real, fresh price inside the zone can say Enter.** Everything else says Watch, or Skip with a reference zone. Ticker, card and share page take the word from one place (`judge`).
3. **No fill, no missed gain.** Ideas not traded fall into four groups: could be filled, no price in the zone, unknown, no room. Only the first has an amount, with profit given up and loss avoided side by side. What chasing would have made is another trade with its own fill rule and the same cash. It isn't shown.
4. **One book in whole cents** for trades, calendar, month and account. Rounding happens for display only, and the page says so.
5. **A stop is a plan.** Planned loss at assumed fills, never a maximum. The stop budget of swing trades and a limit for the whole account are two things. The second isn't chosen.
6. **Stress by position.** Longs lose, a short earns if it falls too, costs, all positions added, longs minus shorts, and the short alone jumping past its stop.

Open: short results leave out borrowing. The mockup says so. A real one needs the rate.
