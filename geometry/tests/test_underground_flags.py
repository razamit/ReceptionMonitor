"""The underground flag switches F7 of the privacy filter on, so every station whose
platform point lies in a tunnel needs a decision (docs/reports/W02.md, finding 8)."""

# In a tunnel, and without the flag on purpose. The reason is in lines.yaml.
IN_TUNNEL_NOT_FLAGGED = {"raanana-south"}


def test_every_station_in_a_tunnel_is_flagged_or_decided(s1, s2):
    inside = {r["station_id"] for r in s2.stations_on_lines
              for a, b in s2.tunnels[r["line_id"]] if a <= r["km"] <= b}
    flagged = {sid for sid, st in s1.cfg["stations"].items() if st["underground"]}
    assert inside - flagged == IN_TUNNEL_NOT_FLAGGED
    # Flagged without a mapped tunnel at the platform: the airport is a cutting in OSM.
    assert flagged - inside == {"ben-gurion-airport"}
