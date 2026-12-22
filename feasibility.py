"""Could a study find the edge it is looking for? Run this before the study, not after."""
import argparse

from regimes import MIN_BLOCKS, quantile


def detectable(half_width, blocks, power=0.8):
    """Smallest true mean whose 95% range clears zero with the given chance. Same units as the input."""
    if blocks < 2 or half_width <= 0:
        raise ValueError("Use at least two blocks and a positive range")
    df = blocks-1
    return half_width*(1+quantile(df, power)/quantile(df))


def blocks_needed(half_width, blocks, edge, limit=100_000):
    """Blocks required for a plausible edge, if noise per block stays the same."""
    if edge <= 0:
        raise ValueError("Use a positive edge")
    noise = half_width/quantile(blocks-1)*blocks**0.5
    low, high = 2, limit
    while low < high:
        n = (low+high)//2
        if detectable(noise/n**0.5*quantile(n-1), n) <= edge:
            high = n
        else:
            low = n+1
    return low


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--range", type=float, required=True, help="Half width of a 95%% range from earlier or generated data, bp")
    parser.add_argument("--blocks", type=int, required=True, help="20-session blocks behind that range")
    parser.add_argument("--edge", type=float, required=True, help="Largest edge you honestly expect, bp")
    args = parser.parse_args(argv)
    try:
        smallest = detectable(args.range, args.blocks)
        needed = blocks_needed(args.range, args.blocks, args.edge)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Smallest edge this can find · {smallest:.0f} bp · expected edge {args.edge:g} bp")
    print(f"Blocks · {args.blocks} now · about {needed} needed (one year holds about 13)")
    ok = smallest <= args.edge and args.blocks >= MIN_BLOCKS
    print("Worth running" if ok else "Do not run · it would most likely say nothing either way")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
