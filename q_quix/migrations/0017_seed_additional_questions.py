from django.db import migrations


QUESTION_BANK = {
    "bece-mathematics": [
        ("What is 3/4 + 1/8 in simplest form?", ("5/8", "7/8", "1", "1 1/8", "3/8"), "B"),
        ("A rectangle is 12 cm long and 5 cm wide. What is its area?", ("17 cm²", "34 cm²", "60 cm²", "120 cm²", "30 cm²"), "C"),
        ("A square has sides of 7 cm. What is its perimeter?", ("14 cm", "21 cm", "28 cm", "49 cm", "35 cm"), "C"),
        ("A sum of ₦40 is shared in the ratio 3:5. How much does the smaller share receive?", ("₦10", "₦12", "₦15", "₦20", "₦25"), "C"),
        ("Solve 2x + 7 = 19.", ("5", "6", "7", "8", "13"), "B"),
        ("Find the mean of 4, 6, 8 and 10.", ("6", "7", "8", "9", "28"), "B"),
        ("Which fraction is equal to 0.6?", ("1/6", "2/5", "3/5", "6/5", "5/6"), "C"),
        ("Two angles of a triangle are 50° and 60°. What is the third angle?", ("60°", "65°", "70°", "80°", "110°"), "C"),
        ("Three notebooks cost ₦250 each. What is their total cost?", ("₦500", "₦650", "₦700", "₦750", "₦1,000"), "D"),
    ],
    "bece-science": [
        ("Which process do green plants use to make food from water and carbon dioxide?", ("Respiration", "Photosynthesis", "Digestion", "Excretion", "Fermentation"), "B"),
        ("Which blood cells carry most oxygen around the human body?", ("Red blood cells", "White blood cells", "Platelets", "Nerve cells", "Skin cells"), "A"),
        ("At what temperature does pure water freeze on the Celsius scale?", ("0°C", "10°C", "32°C", "50°C", "100°C"), "A"),
        ("Which unit is used to measure electric current?", ("Ampere", "Joule", "Newton", "Pascal", "Watt"), "A"),
        ("What is the change from liquid water to water vapour called?", ("Condensation", "Freezing", "Melting", "Evaporation", "Deposition"), "D"),
        ("Which planet is closest to the Sun?", ("Venus", "Earth", "Mercury", "Mars", "Jupiter"), "C"),
        ("In a simple circuit, which component supplies electrical energy?", ("Switch", "Connecting wire", "Battery", "Bulb", "Fuse"), "C"),
        ("Which force usually opposes the motion of one surface over another?", ("Gravity", "Magnetism", "Friction", "Upthrust", "Tension"), "C"),
        ("An animal that feeds mainly on plants is called a:", ("Carnivore", "Herbivore", "Omnivore", "Parasite", "Decomposer"), "B"),
    ],
    "wassce-mathematics": [
        ("What are the roots of x² - 5x + 6 = 0?", ("1 and 6", "2 and 3", "-2 and -3", "3 and 5", "-1 and -6"), "B"),
        ("Find the gradient of the straight line through (2, 3) and (6, 11).", ("1/2", "2", "4", "8", "14"), "B"),
        ("A bag contains 3 red balls and 2 blue balls. What is the probability of choosing a red ball at random?", ("2/5", "3/5", "1/2", "3/2", "1/5"), "B"),
        ("Solve simultaneously: x + y = 7 and x - y = 1.", ("x = 3, y = 4", "x = 4, y = 3", "x = 5, y = 2", "x = 7, y = 1", "x = 2, y = 5"), "B"),
        ("What is the area of a circle of radius 7 cm, in terms of π?", ("7π cm²", "14π cm²", "28π cm²", "49π cm²", "98π cm²"), "D"),
        ("What is the exact value of sin 30°?", ("0", "1/2", "√2/2", "√3/2", "1"), "B"),
        ("Evaluate log₁₀ 1000.", ("1", "2", "3", "10", "100"), "C"),
        ("An arithmetic sequence has first term 5 and common difference 3. What is its 10th term?", ("27", "29", "30", "32", "35"), "D"),
    ],
    "wassce-science": [
        ("The atomic number of an element is equal to the number of its:", ("Neutrons", "Protons", "Electron shells", "Nucleons", "Isotopes"), "B"),
        ("A solution with pH 3 is best described as:", ("Strongly acidic", "Neutral", "Weakly alkaline", "Strongly alkaline", "A pure salt"), "A"),
        ("A 12 V supply is connected across a 4 Ω resistor. What current flows?", ("0.3 A", "2 A", "3 A", "8 A", "48 A"), "C"),
        ("Which products are formed during photosynthesis?", ("Glucose and oxygen", "Carbon dioxide and water", "Protein and nitrogen", "Starch and carbon dioxide", "Water and minerals"), "A"),
        ("What is the usual result of mitosis in a body cell?", ("Four genetically different cells", "Two genetically identical daughter cells", "Two cells with half the chromosomes", "One cell without a nucleus", "Four cells with doubled chromosomes"), "B"),
        ("A covalent bond is formed when atoms:", ("Transfer protons", "Share pairs of electrons", "Share neutrons", "Lose their nuclei", "Exchange whole atoms"), "B"),
        ("A metal sample has a mass of 200 g and a volume of 50 cm³. What is its density?", ("0.25 g/cm³", "2 g/cm³", "4 g/cm³", "50 g/cm³", "250 g/cm³"), "C"),
        ("Which particle is emitted from the cathode when molten sodium chloride is electrolysed?", ("Chloride ion", "Sodium atom", "Chlorine molecule", "Proton", "Hydroxide ion"), "B"),
    ],
    "teacher-licence-gpk": [
        ("A teacher checks learners' understanding during a lesson and adjusts instruction immediately. This is primarily:", ("Summative assessment", "Formative assessment", "Norm-referenced grading", "Aptitude testing", "School inspection"), "B"),
        ("Which document sets out tailored learning goals and support for a learner with identified special educational needs?", ("Class register", "Individualized Education Plan", "Scheme of work", "School timetable", "Lesson note"), "B"),
        ("In the revised Bloom's taxonomy, which process is at the highest level?", ("Remember", "Understand", "Apply", "Evaluate", "Create"), "E"),
        ("A learner struggles to read a passage independently. Which response best supports progress?", ("Give a shorter text with no learning goal", "Model a reading strategy, practise it together, then provide guided practice", "Ask the learner to copy the passage repeatedly", "Exclude the learner from reading activities", "Move on without checking understanding"), "B"),
        ("Which feedback is most likely to help a learner improve?", ("A general comment given long after the task", "Specific, timely guidance linked to the learning goal", "A grade with no explanation", "Comparing the learner with a classmate", "Praise unrelated to the work"), "B"),
        ("Which is the strongest example of a measurable lesson objective?", ("Learners will appreciate fractions", "Learners will know mathematics", "Learners will solve four of five fraction-addition problems correctly", "The teacher will explain fractions", "Fractions will be covered"), "C"),
        ("A learner discloses information suggesting they may be at risk of harm. What should the teacher do first?", ("Promise to keep it secret", "Investigate and confront the suspected person", "Listen calmly and report promptly through the school's safeguarding procedure", "Discuss the disclosure with other learners", "Wait until the end of term"), "C"),
        ("An assessment is valid when it:", ("Produces the same score for every learner", "Measures the learning outcome it is intended to measure", "Contains the largest possible number of questions", "Is marked only by the class teacher", "Uses only multiple-choice questions"), "B"),
    ],
    "current-affairs-general-knowledge": [
        ("Where is the headquarters of the African Union located?", ("Abuja, Nigeria", "Addis Ababa, Ethiopia", "Nairobi, Kenya", "Accra, Ghana", "Cairo, Egypt"), "B"),
        ("Where is the headquarters of the Economic Community of West African States (ECOWAS)?", ("Lagos, Nigeria", "Dakar, Senegal", "Abuja, Nigeria", "Lomé, Togo", "Accra, Ghana"), "C"),
        ("How many Sustainable Development Goals (SDGs) did the United Nations adopt?", ("8", "12", "15", "17", "20"), "D"),
        ("Which United Nations agency leads international public-health work?", ("UNESCO", "WHO", "ILO", "FAO", "UNHCR"), "B"),
        ("What does the abbreviation COP mean in the name of the UN climate conference?", ("Council of Presidents", "Conference of the Parties", "Committee on Pollution", "Convention of Parliament", "Climate Observation Programme"), "B"),
        ("What is the official currency of Nigeria?", ("Cedi", "Naira", "Dalasi", "Shilling", "Rand"), "B"),
        ("On which date does Nigeria observe Democracy Day?", ("1 May", "12 June", "1 October", "25 December", "29 May"), "B"),
        ("In which city is the main headquarters of the United Nations located?", ("Geneva", "Paris", "New York City", "Vienna", "The Hague"), "C"),
    ],
}


def seed_questions(apps, schema_editor):
    Category = apps.get_model("q_quix", "ExamCategory")
    Subject = apps.get_model("q_quix", "Subject")
    Question = apps.get_model("q_quix", "Question")
    database = schema_editor.connection.alias

    category_specs = (
        ("BECE", "bece"),
        ("WASSCE", "wassce"),
        ("Teacher Licence Examination", "teacher-licence-examination"),
        ("Current Affairs", "current-affairs"),
    )
    categories = {}
    for name, slug in category_specs:
        category = Category.objects.using(database).filter(name=name).first()
        if category is None:
            category, _ = Category.objects.using(database).get_or_create(
                slug=slug,
                defaults={"name": name, "is_active": True},
            )
        categories[slug] = category

    subject_specs = (
        ("bece-mathematics", "bece", "Mathematics", "mathematics"),
        ("bece-science", "bece", "Science", "science"),
        ("wassce-mathematics", "wassce", "Mathematics", "mathematics"),
        ("wassce-science", "wassce", "Science", "science"),
        (
            "teacher-licence-gpk",
            "teacher-licence-examination",
            "General Professional Knowledge",
            "general-professional-knowledge",
        ),
        (
            "current-affairs-general-knowledge",
            "current-affairs",
            "General Knowledge",
            "general-knowledge",
        ),
    )
    subjects = {}
    for key, category_slug, name, slug in subject_specs:
        subject = Subject.objects.using(database).filter(
            category_id=categories[category_slug].pk,
            name=name,
        ).first()
        if subject is None:
            subject, _ = Subject.objects.using(database).get_or_create(
                category_id=categories[category_slug].pk,
                slug=slug,
                defaults={"name": name, "is_active": True},
            )
        subjects[key] = subject

    for subject_key, questions in QUESTION_BANK.items():
        subject = subjects[subject_key]
        for text, options, correct_option in questions:
            Question.objects.using(database).get_or_create(
                subject_id=subject.pk,
                text=text,
                defaults={
                    "option_a": options[0],
                    "option_b": options[1],
                    "option_c": options[2],
                    "option_d": options[3],
                    "option_e": options[4],
                    "correct_option": correct_option,
                    "time_limit_seconds": 30,
                    "is_active": True,
                },
            )


class Migration(migrations.Migration):
    dependencies = [
        ("q_quix", "0016_update_timeout_scoring"),
    ]

    operations = [
        migrations.RunPython(seed_questions, migrations.RunPython.noop),
    ]
