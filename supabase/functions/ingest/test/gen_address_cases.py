# Writes address_cases.json: address key texts as Python ipaddress gives them (the
# model's admission.address_key), and one HMAC vector. Run: python3 -I gen_address_cases.py address_cases.json
import ipaddress, json, random, hmac, hashlib, sys
rng = random.Random(5)
cases = []
def v6(groups, style):
    ip = ipaddress.IPv6Address(bytes(sum(([g >> 8, g & 255] for g in groups), [])))
    if style == "exploded": return ip.exploded
    if style == "upper": return ip.compressed.upper()
    return ip.compressed
for i in range(300):
    kind = rng.random()
    if kind < 0.3:
        a = ".".join(str(rng.randint(0, 255)) for _ in range(4))
    else:
        groups = [rng.choice([0, 0, rng.randint(0, 0xffff), rng.randint(0, 0xff)]) for _ in range(8)]
        a = v6(groups, rng.choice(["compressed", "exploded", "upper"]))
    ip = ipaddress.ip_address(a)
    if ip.version == 6 and ip.ipv4_mapped:
        key = str(ip.ipv4_mapped)
    elif ip.version == 6:
        key = str(ipaddress.ip_network(f"{a}/64", strict=False))
    else:
        key = str(ip)
    cases.append([a, key])
cases += [["::ffff:1.2.3.4", "1.2.3.4"], ["::ffff:0102:0304", "1.2.3.4"], ["2001:db8::1", "2001:db8::/64"],
          ["2001:0db8:0000:0000:0001:0000:0000:0001", "2001:db8::/64"], ["fe80::1%eth0", "fe80::/64"],
          ["::1", "::/64"], ["1:2:3:4:5:6:7:8", "1:2:3:4::/64"], ["1:0:0:4::", "1:0:0:4::/64"],
          ["0:0:1:0::", "0:0:1::/64"], ["64:ff9b::192.0.2.33", "64:ff9b::/64"]]
for bad in ["", "1.2.3", "256.1.1.1", "01.2.3.4", "1:2:3:4:5:6:7:8:9", "1::2::3", "abc", "1.2.3.4:80", "[::1]:443", "12345::"]:
    cases.append([bad, None])
secret = b"local-test-limiter-secret-0123456789abcdef"
day = hmac.new(secret, b"rm-limiter-v1|2027-03-26", hashlib.sha256).digest()
vec = hmac.new(day, b"203.0.113.9", hashlib.sha256).hexdigest()
json.dump({"keys": cases, "hmac": {"secret": secret.decode(), "date": "2027-03-26", "key": "203.0.113.9", "hex": vec}},
          open(sys.argv[1], "w"), indent=0)
