"""The battle: a weekly test of scrapeplanner's plans on real public sites (docs/battle.md).

Detection and planning only. Every request the battle sends checks robots.txt, keeps at
least ``net.MIN_GAP`` seconds between two requests to one host, names itself in the
user agent, and stops for the host at the first block or challenge.
"""
