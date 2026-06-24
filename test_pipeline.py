from pipeline import run_pipeline

benchmarks = {
    "AI-Generated": "Artificial intelligence represents a transformative paradigm shift in modern society. It is important to note that while the benefits of AI are numerous, it is equally essential to consider the ethical implications. Furthermore, stakeholders across various sectors must collaborate to ensure responsible deployment.",
    
    "Human-Written": "ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it and i was thirsty for like three hours after. my friend got the spicy version and said it was better. probably won't go back unless someone drags me there",
    
    "Formal Human": "The relationship between monetary policy and asset price inflation has been extensively studied in the literature. Central banks face a fundamental tension between their mandate for price stability and the unintended consequences of prolonged low interest rates on equity and real estate valuations.",
    
    "Edited AI": "I've been thinking a lot about remote work lately. There are genuine tradeoffs — flexibility and no commute on one side, isolation and blurred work-life boundaries on the other. Studies show productivity varies widely by individual and role type."
}

print("Running pipeline benchmarks...\n" + "="*50)
for name, text in benchmarks.items():
    print(f"\nEvaluating: {name}")
    score, attribution, label, details = run_pipeline(text)
    print(f"Combined Score: {score}")
    print(f"Attribution   : {attribution}")
    print(f"Groq LLM Score: {details['llm_score']}")
    # Calculate and display raw values
    import re, math
    words = re.findall(r'\b\w+\b', text.lower())
    ttr = len(set(words)) / len(words) if words else 0
    sentences = [s.strip() for s in re.split(r'[.!?]+', text) if s.strip()]
    lengths = [len(re.findall(r'\b\w+\b', s)) for s in sentences if s.strip()]
    mean = sum(lengths)/len(lengths) if lengths else 0
    std = math.sqrt(sum((x-mean)**2 for x in lengths)/(len(lengths)-1)) if len(lengths) > 1 else 0
    print(f"Raw TTR       : {ttr:.3f} (Expected human threshold: {0.88 - 0.18 * min(1.0, len(words) / 150.0):.3f})")
    print(f"Raw Std Dev   : {std:.3f} sentences")
    print(f"TTR Score     : {details['ttr_score']}")
    print(f"Variance Score: {details['variance_score']}")
    print(f"Used Variance : {details['used_variance']}")
    print(f"Label Text    : {label}")
    print("-"*50)
