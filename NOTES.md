# Design notes

Why high-beta only: in the dev window every asset fell, but
the memecoin names fell and bounced several times harder
than SOL, JITOSOL and WETH. A washout seat in a low-beta
name earns a bounce of the same order as the 15 bps round
trip, while the same seat in RAY or WIF earns multiples of
it. Concentrating the four seats on FARTCOIN, POPCAT, RAY
and WIF keeps every seat in a name that can actually pay.

Why the probe sleeve is gated on SOL: shallow eight-hour
dips are exhaustion only when the market is calm. When SOL
itself is down more than 2% over 24 hours, a shallow dip in
a memecoin is usually the first leg of a deeper fall, and
probe seats bleed. The gate keeps the sleeve for quiet
tape, where it adds breadth and trade count, and shuts it
in a falling market, where only deep washouts earn seats.

Guardrail insurance: if the window stays quiet and fewer
than ten orders have been sent by bar 36, 1.2% eight-hour
dips in high-beta names open 3% micro seats. The fee drag
is tiny and the eight-trade minimum clears even if no real
washout ever arrives.

Why quick harvest: the final is 72 bars. A position opened
late has no time to recover, so take-profit scales with
washout depth, the trailing stop arms early, and nothing
is held past 24 bars. Cash is the default state; the bot
must beat buy-and-hold, and in a falling final window cash
plus a few harvested bounces does that.
