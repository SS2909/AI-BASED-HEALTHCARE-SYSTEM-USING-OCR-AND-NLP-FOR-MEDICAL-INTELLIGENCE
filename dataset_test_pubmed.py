from datasets import load_dataset
from utils.summarizer import generate_summary, generate_eli12_from_normal
import csv

print("Loading PubMed dataset (streaming mode)...")

dataset = load_dataset(
    "scientific_papers",
    "pubmed",
    split="train",
    streaming=True
)

results = []

for i, item in enumerate(dataset):
    if i == 25:
        break

    print(f"Processing sample {i+1}...")

    text = item["article"]

    normal_summary = generate_summary(text, mode="normal")
    eli12_summary = generate_eli12_from_normal(normal_summary)

    results.append({
        "sample_id": i + 1,
        "normal_summary": normal_summary,
        "eli12_summary": eli12_summary
    })

# Save results to CSV
with open("evaluation_results.csv", "w", newline='', encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["Sample_ID", "Normal_Summary", "ELI12_Summary"])

    for r in results:
        writer.writerow([r["sample_id"], r["normal_summary"], r["eli12_summary"]])

print("\nProcessing complete.")
print("Saved evaluation_results.csv")
