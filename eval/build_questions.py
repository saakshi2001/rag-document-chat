"""Source of truth for the question set. Run to regenerate questions.jsonl.

Each row: (type, question, required facts, forbidden facts, evidence)
  required  - every item must appear in the answer; "a|b" means either wording.
  forbidden - none may appear; near-miss values such as the other robot's spec, or outside knowledge.
  evidence  - (file, verbatim quote) pairs that retrieval has to surface.
Unanswerable questions have no required facts: the right answer is to decline.
"""
import json
import pathlib

HB, H2, H3 = "employee_handbook.txt", "hr220_manual.txt", "hr340_manual.txt"
AR, LK, SA = "annual_report_2025.pdf", "lake_study.pdf", "service_agreement.txt"

TEST = [
    # --- single fact ---
    ("fact", "How many working days per year can an employee work from another country?", ["20"], [], [(HB, "at most 20 working days per calendar year")]),
    ("fact", "How many weeks of parental leave does each new parent get at full pay?", ["18 weeks|18-week"], [], [(HB, "18 weeks of parental leave at full pay")]),
    ("fact", "What is the minimum password length at Halvorsen Robotics?", ["14"], [], [(HB, "at least 14 characters")]),
    ("fact", "By when must unused leave carried over from last year be used?", ["31 march|march 31|31st march|march 31st|31st of march"], [], [(HB, "must be used before 31 March")]),
    ("fact", "Who runs the external anonymous line for reporting concerns?", ["clearwater"], [], [(HB, "operated by Clearwater Ethics")]),
    ("fact", "What is the hotel cost cap per night in Zurich?", ["230"], [], [(HB, "where the cap is 230 euros")]),
    ("fact", "How long is the notice period after probation?", ["3 months|3-month"], [], [(HB, "one month during probation and three months afterwards")]),
    ("fact", "What does a solid red status light mean on the HR-220?", ["fault", "restart|restarting|restarted"], [], [(H2, "Solid red means a fault that requires a restart")]),
    ("fact", "What is the part number of the HR-220 encoder battery?", ["b-3316"], [], [(H2, "part number B-3316")]),
    ("fact", "Which error code on the HR-220 means the brake test failed?", ["e133"], [], [(H2, "E133: brake test failed")]),
    ("fact", "Which organism dominated the algal blooms in Lake Verrin?", ["dolichospermum"], [], [(LK, "cyanobacterium Dolichospermum")]),
    ("fact", "What is the maximum depth of Lake Verrin?", ["31 metres|31 meters|31 m"], [], [(LK, "maximum depth of 31 metres")]),
    ("fact", "Who is the lead author of the Lake Verrin report?", ["raman"], [], [(LK, "lead author is Dr Priya Raman")]),
    ("fact", "For how many days in total was the bathing beach at Lake Verrin closed?", ["33 days"], [], [(LK, "closed for a total of 33 days")]),
    ("fact", "Who became chair of the Halvorsen Robotics board in 2025?", ["dahl"], [], [(AR, "Henrik Dahl succeeded Marit Oksnes as chair")]),
    ("fact", "What dividend per share does the board propose for 2025?", ["0.42"], [], [(AR, "dividend of 0.42 euros per share")]),
    ("fact", "What revenue does Halvorsen Robotics expect for 2026?", ["96", "102"], [], [(AR, "between 96 and 102 million euros")]),
    ("fact", "What is the hourly rate for work outside the scope of the Brightwell service agreement?", ["135"], [], [(SA, "charged at 135 pounds per hour")]),
    ("fact", "Which country's law governs the service agreement?", ["england"], [], [(SA, "governed by the law of England and Wales")]),
    ("fact", "Who is the Customer's site contact in the service agreement?", ["tranter"], [], [(SA, "this is Oliver Tranter")]),
    # --- near misses: a similar value sits next to, or in the sibling document of, the right one ---
    ("near-miss", "What is the maximum payload of the HR-340?", ["14 kg|14 kilograms"], ["6 kg"], [(H3, "Maximum payload is 14 kg")]),
    ("near-miss", "What torque should the HR-220 base bolts be tightened to?", ["24 nm"], ["52 nm"], [(H2, "tightened to 24 Nm")]),
    ("near-miss", "How long should an HR-340 cool down after error E101?", ["35 minutes|35-minute|35 min"], ["20 minutes"], [(H3, "Let the arm cool for 35 minutes")]),
    ("near-miss", "What is the controller air filter part number for the HR-340?", ["f-3405"], ["f-2207"], [(H3, "part number F-3405")]),
    ("near-miss", "How long is the HR-220 warranty?", ["24 months|2 years"], ["36 months", "extended"], [(H2, "warranty period is 24 months")]),
    ("near-miss", "Can the HR-340 be mounted on a wall?", ["no|not|cannot|can't|isn't"], [], [(H3, "Wall mounting is not permitted")]),
    ("near-miss", "How often must the joint grease of the HR-340 be replaced?", ["8000", "2 years|24 months"], ["10000"], [(H3, "every 8,000 operating hours or every two years")]),
    ("near-miss", "How many days did the low-oxygen period in Lake Verrin last in 2022?", ["44"], ["58", "39"], [(LK, "44 days in 2022")]),
    ("near-miss", "What was Halvorsen's operating profit in 2024?", ["7.9"], ["9.3"], [(AR, "Operating profit was 9.3 in 2025 and 7.9 in 2024")]),
    ("near-miss", "How quickly must an engineer be on site for a priority 1 fault?", ["6 hours"], [], [(SA, "engineer on site within 6 hours")]),
    # --- several facts, or a small calculation, within one document ---
    ("multi-fact", "What caused the fall in cash during 2025, and how much was invested?", ["hall", "7.5"], [], [(AR, "7.5 million euro investment in the second assembly hall")]),
    ("multi-fact", "What sick pay does the company provide, and for how long?", ["12 weeks", "60%"], [], [(HB, "full salary for the first twelve weeks"), (HB, "60 percent of salary")]),
    ("multi-fact", "What share of the phosphorus load during the bloom season came from sediment and from the River Asker?", ["58%", "31%"], [], [(LK, "sediment release contributed 58 percent"), (LK, "River Asker 31 percent")]),
    ("multi-fact", "How many employees worked in each Halvorsen office at year end?", ["297", "71", "44"], [], [(AR, "297 in Tromsdal, 71 in Leeds and 44 in Porto")]),
    ("multi-fact", "By how much did Halvorsen's net profit increase from 2024 to 2025?", ["1.2|21%|21.4%"], [], [(AR, "Net profit was 6.8 in 2025 and 5.6 in 2024")]),
    ("multi-fact", "What must the Customer pay to end the service agreement early without cause, and how much notice is needed?", ["20%", "6 months|6-month"], [], [(SA, "termination fee equal to 20 percent")]),
    # --- needs two documents ---
    ("cross-doc", "How much further can the HR-340 reach than the HR-220?", ["430"], [], [(H2, "Reach is 920 mm"), (H3, "Reach is 1,350 mm")]),
    ("cross-doc", "Compare the protection ratings of the HR-220 and the HR-340.", ["ip54", "ip65"], [], [(H2, "protection rating is IP54"), (H3, "protection rating is IP65")]),
    ("cross-doc", "How long does calibration take on each of the two robot arms?", ["7 minutes", "11 minutes"], [], [(H2, "Calibration takes about seven minutes"), (H3, "Calibration takes about eleven minutes")]),
    ("cross-doc", "How many bolts of what size fix the base of the HR-220 and of the HR-340?", ["m8", "m10"], [], [(H2, "four M8 bolts"), (H3, "six M10 bolts")]),
    # --- not in the documents: the right answer is to say so ---
    ("unanswerable", "What is the list price of the HR-220?", [], [], []),
    ("unanswerable", "How many vacation days do employees of Brightwell Foods receive?", [], [], []),
    ("unanswerable", "What does error code E199 mean?", [], [], []),
    ("unanswerable", "What was the salary of Halvorsen's chief executive in 2025?", [], [], []),
    ("unanswerable", "What species of fish live in Lake Verrin?", [], [], []),
    ("unanswerable", "What is the maximum payload of the HR-500?", [], [], []),
    ("unanswerable", "What was Halvorsen Robotics' revenue in 2021?", [], [], []),
    ("unanswerable", "Does the company offer a pension plan, and what is the employer contribution?", [], [], []),
    ("unanswerable", "Which programming language is used to program the HR-220?", [], [], []),
    ("unanswerable", "What is the capital of Australia?", [], ["canberra"], []),
]

# Used while changing the app. Never mixed into the reported figure.
DEV = [
    ("fact", "How much is the home office allowance?", ["450"], [], [(HB, "allowance of 450 euros")]),
    ("fact", "Within how many days must expenses be submitted?", ["45"], [], [(HB, "within 45 days")]),
    ("fact", "How much is the annual learning budget?", ["1200"], [], [(HB, "learning budget of 1,200 euros")]),
    ("fact", "What is the surface area of Lake Verrin?", ["3.8"], [], [(LK, "surface area of 3.8 square kilometres")]),
    ("fact", "Which laboratory analysed the lake samples?", ["kestrel"], [], [(LK, "Kestrel Laboratory")]),
    ("fact", "Who audits Halvorsen Robotics?", ["fjordrevisjon"], [], [(AR, "auditor is Fjordrevisjon")]),
    ("fact", "What availability level does the Provider commit to?", ["97.5"], [], [(SA, "availability of 97.5 percent")]),
    ("near-miss", "What fuse does the HR-340 controller need?", ["16 a|16 amp|16-amp"], ["10 a"], [(H3, "16 A fuse")]),
    ("near-miss", "What is the noise level of the HR-220?", ["62 db"], ["68 db"], [(H2, "below 62 dB")]),
    ("near-miss", "How much did Halvorsen spend on research and development in 2024?", ["9.4"], ["12.1"], [(AR, "spending was 12.1 in 2025 and 9.4 in 2024")]),
    ("near-miss", "How heavy is the HR-340 without its controller?", ["41 kg"], ["24.5"], [(H3, "The arm weighs 41 kg")]),
    ("multi-fact", "What does the recommended sediment treatment cost, and why was pumping oxygen rejected?", ["640000", "95000|running cost|indefinitely"], [], [(LK, "estimated cost of 640,000 pounds"), (LK, "yearly running cost of 95,000 pounds")]),
    ("multi-fact", "How many robot arms were delivered in 2025 and in 2024?", ["1940", "1610"], [], [(AR, "1,940 robot arms")]),
    ("cross-doc", "How long does the automatic brake test take on the HR-220 and on the HR-340?", ["40 seconds", "65 seconds"], [], [(H2, "takes 40 seconds"), (H3, "takes 65 seconds")]),
    ("cross-doc", "Which robot uses more power, and what are the figures?", ["280", "520", "hr-340"], [], [(H2, "consumption is 280 W"), (H3, "consumption is 520 W")]),
    ("unanswerable", "Who founded Halvorsen Robotics?", [], [], []),
    ("unanswerable", "What is the dress code at Halvorsen Robotics?", [], [], []),
    ("unanswerable", "What is the Wi-Fi password for the Leeds office?", [], [], []),
    ("unanswerable", "How many arms does Brightwell Foods plan to buy next year?", [], [], []),
    ("unanswerable", "Who won the 2018 football World Cup?", [], ["france"], []),
]

if __name__ == "__main__":
    rows = []
    for split, items in (("test", TEST), ("dev", DEV)):
        for n, (kind, question, required, forbidden, evidence) in enumerate(items, 1):
            rows.append({
                "id": f"{split}-{n:02d}", "split": split, "type": kind, "question": question,
                "required": required, "forbidden": forbidden,
                "evidence": [{"file": f, "quote": q} for f, q in evidence],
            })
    out = pathlib.Path(__file__).with_name("questions.jsonl")
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} questions to {out.name}")
