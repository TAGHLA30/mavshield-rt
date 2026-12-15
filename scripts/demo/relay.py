"""Plain UDP relay with NO security checks (for scene 1). usage: relay.py GCS_PORT DRONE_PORT"""
import select, socket, sys
gp, dp = int(sys.argv[1]), int(sys.argv[2])
g = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); g.bind(("127.0.0.1", gp))
d = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); d.bind(("127.0.0.1", dp))
gcs = drone = None
print(f"plain relay {gp} <-> {dp}: forwards everything, checks nothing", flush=True)
while True:
    for s in select.select([g, d], [], [])[0]:
        data, addr = s.recvfrom(4096)
        if s is g:                    # from a ground station (or an attacker)
            gcs = gcs or addr
            if drone: d.sendto(data, drone)
        else:                         # from the drone
            drone = drone or addr
            if gcs: g.sendto(data, gcs)
