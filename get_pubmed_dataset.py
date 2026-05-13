from datasets import load_dataset

dataset = load_dataset(
    "scientific_papers",
    "pubmed",
    split="train[:1%]"
)

print(dataset)
print(dataset.column_names)
