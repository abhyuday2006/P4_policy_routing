import csv
import statistics
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ms = [float(r["ms"]) for r in csv.DictReader(open("results.csv"))]
med = statistics.median(ms)

plt.figure(figsize=(7, 3.5))
plt.plot(range(1, len(ms) + 1), ms, "o-", markersize=4)
plt.axhline(med, linestyle="--", color="gray", label="median %.2f ms" % med)
plt.xlabel("Policy change (run)")
plt.ylabel("Time to update s1 (ms)")
plt.title("Live policy update via P4Runtime MODIFY (BMv2)")
plt.legend()
plt.tight_layout()
plt.savefig("policy_update_latency.png", dpi=150)
print("saved policy_update_latency.png")
