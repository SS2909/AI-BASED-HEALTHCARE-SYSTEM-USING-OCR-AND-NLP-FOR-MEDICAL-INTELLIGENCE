import json

# Load MedQuAD dataset
with open("data/medquad_qa.json", encoding="utf-8") as f:
    qa_data = json.load(f)

print("Total QA pairs loaded:", len(qa_data))


def verify_question(query):
    query = query.lower()

    matches = []

    for qa in qa_data:
        if query in qa["question"].lower():
            matches.append(qa)

    if not matches:
        print("\nNo exact match found for:", query)
        return

    print("\nFound", len(matches), "matching questions\n")

    for i, m in enumerate(matches[:5]):  # show first 5 matches
        print("Match", i + 1)
        print("Question:", m["question"])
        print("Answer preview:", m["answer"][:200], "...\n")


# Ask user input
while True:

    question = input("\nEnter question to verify (or type exit): ")

    if question.lower() == "exit":
        break

    verify_question(question)