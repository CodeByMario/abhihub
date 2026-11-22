"""
Curriculum Catalog containing detailed syllabus and course structures
extracted from GHRCE UG Scheme & Curriculum 2023 (NEP 2020) and 2022 Scheme.
"""

CURRICULUM_CATALOG = [
    {
        "semester": 1,
        "subject_code": "UNBSL103",
        "subject_name": "Matrices and Differential Calculus",
        "category": "BSC1",
        "credits": 3,
        "objectives": [
            "To introduce concepts of matrices in the field of Engineering.",
            "To develop skills in student to solve engineering problems based on Matrices.",
            "To introduce concepts of Differential Calculus & Vector Calculus in the field of Engineering."
        ],
        "outcomes": [
            {"co": "CO1", "text": "Understand and use theory of Matrices to solve system of linear equations."},
            {"co": "CO2", "text": "Determine Eigen values and Eigen vectors and apply to engineering problems."},
            {"co": "CO3", "text": "Apply concepts of differentiation in solving engineering problems."},
            {"co": "CO4", "text": "Use applications of partial differentiation to solve engineering problems."},
            {"co": "CO5", "text": "Apply knowledge of vector differentiation to engineering problems."}
        ],
        "units": [
            {"unit": 1, "title": "Matrices", "hours": 8, "contents": "Review of Matrix, Gauss Elimination method, Inverse by Partitioning, Rank of matrix, Consistency of linear equations, Linear dependence."},
            {"unit": 2, "title": "Characteristics equation and Eigen values", "hours": 9, "contents": "Eigen values & properties, Eigen vectors, Diagonal form, Cayley Hamilton theorem, Sylvester theorem."},
            {"unit": 3, "title": "Differential Calculus of single variable", "hours": 7, "contents": "Limits, continuity, Mean value theorem, Leibnitz Theorem, Taylor's & Maclaurin series, Curve Tracing."},
            {"unit": 4, "title": "Differential Calculus of several variables", "hours": 8, "contents": "Partial derivatives, Euler's theorem, Jacobian, Hessian matrix, Maxima/minima, Lagrange multipliers."},
            {"unit": 5, "title": "Vector Calculus", "hours": 7, "contents": "Gradient, Directional derivatives, Divergence and Curl of vector point function, Solenoidal and Irrotational fields."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Higher Engineering Mathematics: B. S. Grewal, Khanna Publishers."},
            {"type": "TEXTBOOK", "details": "Advanced Engineering Mathematics: Erwin Kreyszig, John Wiley & Sons."}
        ]
    },
    {
        "semester": 1,
        "subject_code": "UNBSL101 / UNBSP101",
        "subject_name": "Engineering Physics",
        "category": "BSC2",
        "credits": 3,
        "objectives": [
            "Fundamentals of electric and magnetic fields and related devices.",
            "Concepts of laser, optoelectronics, and quantum mechanics."
        ],
        "outcomes": [
            {"co": "CO1", "text": "Identify trajectories of electrons in EM fields and operate devices."},
            {"co": "CO2", "text": "Explain working of Laser and use for engineering applications."},
            {"co": "CO3", "text": "Identify optoelectronic devices (LED, OLED, solar cells)."},
            {"co": "CO4", "text": "Appraise concepts of Quantum Mechanics and solve numericals."},
            {"co": "CO5", "text": "Demonstrate knowledge of Physics involved in Quantum Computing."}
        ],
        "units": [
            {"unit": 1, "title": "Electron Ballistics and Optics", "hours": 6, "contents": "Trajectories of electrons, Bethe's law, Electron Lens, Electron microscope, CRO."},
            {"unit": 2, "title": "LASER", "hours": 4, "contents": "Coherence, Einstein Coefficient, He-Ne, Semiconductor laser, Pulse Laser Deposition."},
            {"unit": 3, "title": "Semiconductor Physics", "hours": 5, "contents": "Band Theory of Solids, Hall Effect, OLED, Photovoltaic Cell."},
            {"unit": 4, "title": "Fundamentals of Quantum Physics", "hours": 6, "contents": "Uncertainty Principle, Schrodinger equation, Operators, Particle in 1D box, tunneling."},
            {"unit": 5, "title": "Applications of Quantum Physics", "hours": 5, "contents": "SEM, TEM, Quantum Computing: Superposition, Entanglement, Qubits, Quantum Logic Gates."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Fundamentals of Physics, Halliday & Resnick, Wiley."},
            {"type": "TEXTBOOK", "details": "Concepts of Modern Physics, Beiser et al., TMH."}
        ]
    },
    {
        "semester": 1,
        "subject_code": "UNEEL101 / UNEEP101",
        "subject_name": "Basic Electrical Engineering",
        "category": "ESC1",
        "credits": 4,
        "objectives": ["Circuit elements, electrical machines, energy management and safety."],
        "outcomes": [
            {"co": "CO1", "text": "Remember fundamentals of Electric Circuits."},
            {"co": "CO2", "text": "Understand magnetic circuit quantities."},
            {"co": "CO3", "text": "Identify AC Circuit configurations and power factor."},
            {"co": "CO4", "text": "Compare AC and DC machines."},
            {"co": "CO5", "text": "Estimate Energy Audit for Energy Management and Safety."}
        ],
        "units": [
            {"unit": 1, "title": "Fundamentals of Electric Circuits", "hours": 7, "contents": "Ohm's Law, KVL, KCL, Superposition theorem with DC sources, series/parallel combinations."},
            {"unit": 2, "title": "Magnetic Circuits", "hours": 7, "contents": "Flux, flux density, MMF, reluctance, permeability, B-H curve, hysteresis."},
            {"unit": 3, "title": "A. C. Circuits", "hours": 7, "contents": "Sinusoidal waveforms, phasor representations, RLC series circuit, power factor."},
            {"unit": 4, "title": "Electrical Machines", "hours": 5, "contents": "Single phase transformer, DC generator and motor, AC machines."},
            {"unit": 5, "title": "Energy Audit & Safety", "hours": 4, "contents": "Energy audit types, earthing, Fuses, MCB, ELCB, house wiring."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Basic Electrical and Electronics Engineering, S. K. Bhattacharya."}
        ]
    },
    {
        "semester": 1,
        "subject_code": "UNECL101 / UNECP101",
        "subject_name": "Digital Logic Design",
        "category": "ESC2",
        "credits": 4,
        "objectives": ["Number systems, digital ICs, combinational and sequential circuit design."],
        "outcomes": [
            {"co": "CO1", "text": "Solve number system codes and conversions."},
            {"co": "CO2", "text": "Identify Digital ICs and implement circuits."},
            {"co": "CO3", "text": "Design canonical logic forms using K-maps."},
            {"co": "CO4", "text": "Demonstrate combinational and sequential logic circuits."},
            {"co": "CO5", "text": "Demonstrate finite state machines."}
        ],
        "units": [
            {"unit": 1, "title": "Number Systems", "hours": 8, "contents": "Binary, octal, hex, signed numbers, complements, binary arithmetic."},
            {"unit": 2, "title": "Boolean Algebra & Logic Gates", "hours": 8, "contents": "Boolean laws, De-Morgan's theorems, TTL, CMOS, SOP and POS canonical forms."},
            {"unit": 3, "title": "Combinational Logic & Circuits", "hours": 8, "contents": "K-maps, encoders, decoders, multiplexers, demultiplexers, arithmetic circuits."},
            {"unit": 4, "title": "Sequential Logic & Circuits", "hours": 8, "contents": "Latches, flip-flops, counters, shift registers, timing specs."},
            {"unit": 5, "title": "Finite State Machines", "hours": 8, "contents": "Mealy and Moore circuits, state diagram and machine design."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Digital Electronics, R. P. Jain, McGraw Hill."}
        ]
    },
    {
        "semester": 1,
        "subject_code": "UNCSL101 / UNCSP101",
        "subject_name": "Computer Programming",
        "category": "VSEC1",
        "credits": 2,
        "objectives": ["Programming basics, algorithmic thinking, modular C programming."],
        "outcomes": [
            {"co": "CO1", "text": "Design algorithms and flowcharts for engineering problems."},
            {"co": "CO2", "text": "Apply control structures (branches, loops)."},
            {"co": "CO3", "text": "Implement functions and pointers."},
            {"co": "CO4", "text": "Recommend 1D and 2D arrays for application problems."},
            {"co": "CO5", "text": "Use structures, unions, and file handling."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Programming", "hours": 2, "contents": "Paradigms, flowcharts, data types, operators, expressions."},
            {"unit": 2, "title": "Control Statements", "hours": 4, "contents": "if-else, switch, while, do-while, for loops, break, continue."},
            {"unit": 3, "title": "Arrays", "hours": 3, "contents": "1D and 2D arrays, indexing, matrix arithmetic operations."},
            {"unit": 4, "title": "Pointers and Functions", "hours": 3, "contents": "Pointers, call by value/reference, modular functions, recursion."},
            {"unit": 5, "title": "Structures and Unions", "hours": 3, "contents": "Structures, members, unions, file I/O operations."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "The C Programming Language, Kernighan & Ritchie."}
        ]
    },
    {
        "semester": 1,
        "subject_code": "UNITL103 / UNITP103",
        "subject_name": "Introduction to Linux",
        "category": "VSEC1",
        "credits": 2,
        "objectives": ["Linux environment, basic CLI commands, shell scripting, process management."],
        "outcomes": [
            {"co": "CO1", "text": "Understand basics of Linux OS."},
            {"co": "CO2", "text": "Master navigation and filesystem commands."},
            {"co": "CO3", "text": "Manage file permissions and shell pipelines."},
            {"co": "CO4", "text": "Write shell scripts and monitor processes."}
        ],
        "units": [
            {"unit": 1, "title": "Linux Environment", "hours": 3, "contents": "Distributions, kernel/shell architecture, VM setup."},
            {"unit": 2, "title": "Linux Commands", "hours": 3, "contents": "ls, cd, pwd, man, cat, grep, cp, mv, rm."},
            {"unit": 3, "title": "Permissions & File Operations", "hours": 3, "contents": "chmod, chown, file permissions, searching with find."},
            {"unit": 4, "title": "Shell Scripting", "hours": 3, "contents": "Pipes, redirection, variables, loops, conditionals, functions."},
            {"unit": 5, "title": "Process Management", "hours": 3, "contents": "ps, top, kill, pgrep, system calls (fork, exec)."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "The Complete Reference Linux, Richard Petersen."}
        ]
    },
    {
        "semester": 1,
        "subject_code": "UNDIL104 / UNDIP104",
        "subject_name": "Data Science Tools",
        "category": "VSEC1",
        "credits": 2,
        "objectives": ["Data science fundamentals, Tableau, spreadsheet analytics."],
        "outcomes": [
            {"co": "CO1", "text": "Understand basic data science toolsets."},
            {"co": "CO2", "text": "Explore Tableau visualization features."},
            {"co": "CO3", "text": "Build charts, dashboards, and calculations."}
        ],
        "units": [
            {"unit": 1, "title": "Sources of Data", "hours": 3, "contents": "Data sources, visualization foundations, first visualization."},
            {"unit": 2, "title": "Tableau Fundamentals", "hours": 6, "contents": "Connecting data, basic charts (line, bar, treemap), Show Me panel, custom calculations."},
            {"unit": 3, "title": "Formatting and Data Manipulation", "hours": 6, "contents": "Formatting tools, editing axes, pivoting data, dashboard publishing."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Smarter Decisions: The Intersection of IoT and Data Science, Jojo Moolayil."}
        ]
    },
    {
        "semester": 1,
        "subject_code": "UNAIL102 / UNAIP102",
        "subject_name": "Data Visualization",
        "category": "VSEC1",
        "credits": 2,
        "objectives": ["Data visualization using Python libraries and advanced Excel tools."],
        "outcomes": [
            {"co": "CO1", "text": "Apply Matplotlib & Seaborn to visualize data."},
            {"co": "CO2", "text": "Create charts for categorical distributions."},
            {"co": "CO3", "text": "Utilize advanced Excel (Power Pivot, Power Query) for dashboards."}
        ],
        "units": [
            {"unit": 1, "title": "Python Visualization Libraries", "hours": 4, "contents": "Matplotlib Pyplot, line styles, markers, Seaborn line plots."},
            {"unit": 2, "title": "Statistical Plots", "hours": 4, "contents": "Scatter plots, histograms, boxplots, multi-histograms, pie charts."},
            {"unit": 3, "title": "Advanced Excel Visualization", "hours": 4, "contents": "Power Pivot, Power Query, 3D Power Map, data cleaning tools."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Python for Data Analysis, Wes McKinney."}
        ]
    },
    {
        "semester": 1,
        "subject_code": "UNHUL101 / UNHUP101",
        "subject_name": "Communication Skills",
        "category": "AEC1",
        "credits": 2,
        "objectives": ["Professional listening, speaking, reading, writing, and presentation skills."],
        "outcomes": [
            {"co": "CO1", "text": "Comprehensive and critical listening skills."},
            {"co": "CO2", "text": "Extempore speaking and oral confidence."},
            {"co": "CO3", "text": "Reading comprehension (skimming, scanning)."},
            {"co": "CO4", "text": "Formal email and letter correspondence."},
            {"co": "CO5", "text": "Audience-centric presentations and non-verbal body language."}
        ],
        "units": [
            {"unit": 1, "title": "Elevation to Course", "hours": 3, "contents": "Ice breaker, SWOC analysis, SMART goals."},
            {"unit": 2, "title": "Communication Skills & Self", "hours": 3, "contents": "English cognizance, self-realization, personal goal charts."},
            {"unit": 3, "title": "LSRW Practical Approach", "hours": 7, "contents": "Listening exercises, extempore speaking, reading strategies."},
            {"unit": 4, "title": "Formal Correspondence", "hours": 4, "contents": "Letter and email formats, creative content framing, prompt writing."},
            {"unit": 5, "title": "Presentation Skills", "hours": 3, "contents": "Slide design, body language, gesture/posture, eye contact."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Communication Book for Budding Professionals, Sindhu Panikar."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNBSL104",
        "subject_name": "Integral Calculus and Differential Equations",
        "category": "BSC3",
        "credits": 3,
        "objectives": ["Integrals, multiple integrals, vector integration, differential equations."],
        "outcomes": [
            {"co": "CO1", "text": "Understand definite integrals and solve area/volume problems."},
            {"co": "CO2", "text": "Evaluate double and triple integrals."},
            {"co": "CO3", "text": "Apply Green's, Gauss, and Stokes theorems."},
            {"co": "CO4", "text": "Solve first order and higher order linear differential equations."},
            {"co": "CO5", "text": "Model engineering systems using differential equations."}
        ],
        "units": [
            {"unit": 1, "title": "Integral Calculus", "hours": 7, "contents": "Area, volume, length, surface area, solid of revolution, differentiation under integral sign."},
            {"unit": 2, "title": "Multiple Integrals", "hours": 8, "contents": "Double integrals, change of variables, change of order, triple integrals."},
            {"unit": 3, "title": "Vector Integration", "hours": 8, "contents": "Line, surface, volume integrals, Gauss divergence, Green's, Stokes theorems."},
            {"unit": 4, "title": "Differential Equations", "hours": 8, "contents": "Linear, exact 1st order DEs, higher order linear DEs with constant coefficients (CF & PI)."},
            {"unit": 5, "title": "Variation of Parameters & Applications", "hours": 8, "contents": "Variation of parameters, Cauchy's and Legendre homogeneous DEs, applications."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Higher Engineering Mathematics, B. S. Grewal."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNBSL105",
        "subject_name": "Linear Algebra and Statistics",
        "category": "BSC4",
        "credits": 3,
        "objectives": ["Statistical regression, random variables, vector spaces, matrix factorizations."],
        "outcomes": [
            {"co": "CO1", "text": "Apply least squares curve fitting and linear regression."},
            {"co": "CO2", "text": "Calculate expectations and distributions of random variables."},
            {"co": "CO3", "text": "Solve problems using Binomial, Poisson, and Normal distributions."},
            {"co": "CO4", "text": "Analyze vector spaces, bases, dimension, and linear transformations."},
            {"co": "CO5", "text": "Perform SVD and diagonalization in linear algebra."}
        ],
        "units": [
            {"unit": 1, "title": "Statistics & Regression", "hours": 8, "contents": "Measures of central tendency, least squares curve fitting, correlation and regression."},
            {"unit": 2, "title": "Random Variables", "hours": 8, "contents": "Continuous & discrete random variables, distribution functions, expectations."},
            {"unit": 3, "title": "Probability Distributions", "hours": 6, "contents": "Binomial, Poisson, and Normal distributions and applications."},
            {"unit": 4, "title": "Vector Spaces & Linear Transformations", "hours": 10, "contents": "Subspaces, linear independence, basis, dimension, Rank-Nullity theorem."},
            {"unit": 5, "title": "Subspaces & SVD", "hours": 10, "contents": "Four fundamental subspaces, eigenspaces, diagonalization, symmetric matrices, Singular Value Decomposition (SVD)."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Linear Algebra and Its Applications, Gilbert Strang."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNBSL102 / UNBSP102",
        "subject_name": "Environmental Chemistry",
        "category": "BSC5",
        "credits": 2,
        "objectives": ["Water treatment, batteries, solid waste management, fuels, pollution control."],
        "outcomes": [
            {"co": "CO1", "text": "Explain water treatment for domestic and industrial use."},
            {"co": "CO2", "text": "Differentiate waste categories and disposal techniques."},
            {"co": "CO3", "text": "Identify batteries and commercial storage applications."},
            {"co": "CO4", "text": "Classify energy sources and fuels."},
            {"co": "CO5", "text": "Apply air and water pollution mitigation principles."}
        ],
        "units": [
            {"unit": 1, "title": "Water Technology", "hours": 6, "contents": "Purification, boiler troubles, softening methods (zeolite, ion-exchange), hardness test."},
            {"unit": 2, "title": "Solid Waste Management", "hours": 4, "contents": "E-waste, plastic, biomedical, agricultural waste collection, segregation, disposal."},
            {"unit": 3, "title": "Battery Technology", "hours": 4, "contents": "Dry cell, lead-acid, lithium-ion battery, fuel cells and applications."},
            {"unit": 4, "title": "Fuel Technology", "hours": 4, "contents": "Coal analysis, calorific value (GCV/NCV), petroleum cracking, gaseous fuels."},
            {"unit": 5, "title": "Pollution & Mitigation", "hours": 4, "contents": "Air and water pollution causes, WHO indices, mitigation methods."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Engineering Chemistry, Jain & Jain, Dhanpat Rai."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNITL102 / UNITP102",
        "subject_name": "Programming for Problem Solving",
        "category": "ESC3",
        "credits": 4,
        "objectives": ["Algorithmic problem solving, Python programming, OOP in Python, file handling."],
        "outcomes": [
            {"co": "CO1", "text": "Understand fundamental programming constructs in Python."},
            {"co": "CO2", "text": "Develop algorithms using iteration and recursion."},
            {"co": "CO3", "text": "Manipulate lists, tuples, dictionaries, and strings."},
            {"co": "CO4", "text": "Apply OOP classes, objects, and polymorphism in Python."},
            {"co": "CO5", "text": "Handle exceptions and read/write file operations."}
        ],
        "units": [
            {"unit": 1, "title": "Algorithmic Problem Solving", "hours": 8, "contents": "Pseudocode, flowcharts, iteration, recursion strategies."},
            {"unit": 2, "title": "Data, Expressions, Statements", "hours": 8, "contents": "Python types (int, float, bool, str, list, set), variables, operator precedence, functions."},
            {"unit": 3, "title": "Control Flow & Functions", "hours": 8, "contents": "Conditionals (if-elif-else), loops (for, while), fruitful functions, scopes."},
            {"unit": 4, "title": "Dictionaries & OOP", "hours": 8, "contents": "Dictionaries, list comprehensions, classes, objects, inheritance."},
            {"unit": 5, "title": "File Handling & Exceptions", "hours": 8, "contents": "try-except-finally, file reading/writing, recent Python trends."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Python Programming using Problem Solving Approach, Reema Thareja."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNAIL101 / UNAIP101",
        "subject_name": "Introduction to Artificial Intelligence and Machine Learning",
        "category": "PCC1",
        "credits": 2,
        "objectives": ["AI history, agent design, search algorithms, foundational ML."],
        "outcomes": [
            {"co": "CO1", "text": "Understand principles and goals of AI & ML."},
            {"co": "CO2", "text": "Differentiate search strategies (informed/uninformed)."},
            {"co": "CO3", "text": "Formulate problems as computational state spaces."},
            {"co": "CO4", "text": "Implement ML algorithms using Python libraries."},
            {"co": "CO5", "text": "Apply Linear/Logistic Regression and clustering."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to AI", "hours": 3, "contents": "Definitions, ethics, intelligent agent architectures, problem solving agents."},
            {"unit": 2, "title": "Problem Solving by Searching", "hours": 4, "contents": "Uninformed & informed search, heuristics, local search, game playing, CSP."},
            {"unit": 3, "title": "Machine Learning Foundations", "hours": 4, "contents": "Supervised/unsupervised/reinforcement learning, data types, preprocessing."},
            {"unit": 4, "title": "Learning Algorithms", "hours": 5, "contents": "Linear regression, assumptions, metrics (SSE, MSE, R2), logistic regression, clustering."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Artificial Intelligence: A Modern Approach, Russell & Norvig."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNCSL102 / UNCSP102",
        "subject_name": "Foundation of Data Analytics",
        "category": "VSEC2",
        "credits": 2,
        "objectives": ["Descriptive and inferential statistics, regression analysis, Tableau dashboards."],
        "outcomes": [
            {"co": "CO1", "text": "Perform descriptive statistics on datasets."},
            {"co": "CO2", "text": "Perform inferential statistics and hypothesis testing."},
            {"co": "CO3", "text": "Apply simple and multiple linear regression."},
            {"co": "CO4", "text": "Apply logistic regression modeling."},
            {"co": "CO5", "text": "Create interactive visualizations using Tableau."}
        ],
        "units": [
            {"unit": 1, "title": "Data Science Buzzwords", "hours": 3, "contents": "Analysis vs analytics, infographic representation, applications."},
            {"unit": 2, "title": "Descriptive Statistics", "hours": 3, "contents": "Population vs sample, measurement levels, central tendency, variance, skewness, correlation."},
            {"unit": 3, "title": "Inferential Statistics", "hours": 3, "contents": "Distributions, Central Limit Theorem, confidence intervals, Student's t-distribution."},
            {"unit": 4, "title": "Linear Regression", "hours": 3, "contents": "SST, SSR, SSE, R-square, adjusted R-square, p-values."},
            {"unit": 5, "title": "Logistic Regression & Dashboards", "hours": 3, "contents": "Logit function, classification, graphical representation, Tableau dashboards."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "The Art of Statistics, David Spiegelhalter."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNITL106 / UNITP106",
        "subject_name": "Fundamentals of Ethical Hacking",
        "category": "VSEC2",
        "credits": 2,
        "objectives": ["Data security, threats, hacking phases, cryptography, investigation."],
        "outcomes": [
            {"co": "CO1", "text": "Explain principles of ethical hacking and CIA triad."},
            {"co": "CO2", "text": "Explain scientific principles of data security and threats."},
            {"co": "CO3", "text": "Identify hacking techniques and phases."},
            {"co": "CO4", "text": "Conduct vulnerability assessment and investigation."}
        ],
        "units": [
            {"unit": 1, "title": "Computer System Security", "hours": 3, "contents": "Threats, vulnerabilities, attack types, cybersecurity principles."},
            {"unit": 2, "title": "Ethical Hacking & Cyberspace", "hours": 3, "contents": "Cyberspace concepts, CIA triad, hacker types, scope."},
            {"unit": 3, "title": "Five Phases of Hacking", "hours": 3, "contents": "Reconnaissance, scanning, gaining access, maintaining access, clearing tracks."},
            {"unit": 4, "title": "Tools and Techniques", "hours": 3, "contents": "Information gathering, vulnerability scanning tools, pen-testing basics."},
            {"unit": 5, "title": "Cryptography & Steganography", "hours": 3, "contents": "Basic ciphers, symmetric & asymmetric encryption, steganography."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Ethical Hacking and Digital Forensics, Narayan Vikrama."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNDIL105 / UNDIP105",
        "subject_name": "IoT Programming",
        "category": "VSEC2",
        "credits": 2,
        "objectives": ["IoT hardware programming, Arduino/NodeMCU/ESP32, sensors and protocols."],
        "outcomes": [
            {"co": "CO1", "text": "Program IoT devices using Arduino and ESP32."},
            {"co": "CO2", "text": "Interface sensors, actuators, and cloud platforms."}
        ],
        "units": [
            {"unit": 1, "title": "IoT Basic Programming", "hours": 8, "contents": "Arduino/ESP32/NodeMCU setup, GPIO pins, control loops, sensors interfacing."},
            {"unit": 2, "title": "IoT Software & Capabilities", "hours": 7, "contents": "Device management, MQTT, HTTP, IoT OS, cloud integration (Google Cloud IoT, Thingsboard)."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Internet of Things with Python, Gaston C. Hillar."}
        ]
    },
    {
        "semester": 2,
        "subject_code": "UNDIL106 / UNDIP106",
        "subject_name": "R programming",
        "category": "VSEC2",
        "credits": 2,
        "objectives": ["Statistical computing with R, data wrangling, visualization."],
        "outcomes": [
            {"co": "CO1", "text": "Apply big data analytics concepts in R."},
            {"co": "CO2", "text": "Create visualizations using base graphics and ggplot2."}
        ],
        "units": [
            {"unit": 1, "title": "R Interpreter & Data Structures", "hours": 6, "contents": "Vectors, matrices, arrays, lists, data frames, control structures."},
            {"unit": 2, "title": "Packages & Data Wrangling", "hours": 8, "contents": "Reading/writing files, cleaning, transforming, statistical summaries, scatter/boxplots."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Hands-on Programming with R, Garrett Grolemund."}
        ]
    },
    {
        "semester": 3,
        "subject_code": "UNBSL201",
        "subject_name": "Discrete Mathematics and Graph Theory",
        "category": "PCC2",
        "credits": 4,
        "objectives": ["Set theory, lattices, graph theory, algebraic structures, combinatorics."],
        "outcomes": [
            {"co": "CO1", "text": "Apply set operations, relations, and orderings."},
            {"co": "CO2", "text": "Apply lattices and Boolean algebra in computing."},
            {"co": "CO3", "text": "Solve graph theory problems (shortest paths, spanning trees)."},
            {"co": "CO4", "text": "Apply algebraic groups and monoids to engineering problems."},
            {"co": "CO5", "text": "Understand combinatorics, pigeonhole principle, and recurrences."}
        ],
        "units": [
            {"unit": 1, "title": "Set Theory", "hours": 8, "contents": "Sets, operations, laws, relations, matrix of relation, equivalence, partial ordering."},
            {"unit": 2, "title": "Lattices & Boolean Algebra", "hours": 9, "contents": "Poset, Hasse diagrams, lattices, Boolean algebra, logic gates, switching circuits."},
            {"unit": 3, "title": "Graph Theory", "hours": 8, "contents": "Subgraphs, paths, cycles, trees, binary trees, Prim's and Kruskal's algorithms."},
            {"unit": 4, "title": "Algebraic Structures", "hours": 8, "contents": "Semigroups, monoids, groups, subgroups, Lagrange's theorem, cyclic groups."},
            {"unit": 5, "title": "Combinatorics & Number Theory", "hours": 9, "contents": "Generating functions, recurrences, counting principles, pigeonhole principle, Diophantine equations."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Discrete Mathematical Structures with Applications to Computer Science, Tremblay & Manohar."}
        ]
    },
    {
        "semester": 3,
        "subject_code": "UNCSL201 / UNCSP201",
        "subject_name": "Data Structure and Algorithms",
        "category": "PCC3",
        "credits": 4,
        "objectives": ["Algorithm analysis, linear lists, stacks, queues, trees, graphs, sorting."],
        "outcomes": [
            {"co": "CO1", "text": "Analyze time and space complexity of searching and sorting algorithms."},
            {"co": "CO2", "text": "Implement stacks, queues, and recursion."},
            {"co": "CO3", "text": "Use singly and doubly linked lists for dynamic memory management."},
            {"co": "CO4", "text": "Construct and balance binary search trees and AVL trees."},
            {"co": "CO5", "text": "Traverse and apply graphs using BFS, DFS, and topological sort."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Data Structures & Sorting", "hours": 8, "contents": "Asymptotic notations, linear arrays, searching, bubble/insertion/selection/merge sort."},
            {"unit": 2, "title": "Stacks, Queues, Recursion", "hours": 8, "contents": "Array & linked stacks, postfix evaluation, Towers of Hanoi, circular queues, deques."},
            {"unit": 3, "title": "Linked Lists", "hours": 7, "contents": "Singly, doubly, and circular linked lists, insertion, deletion, garbage collection."},
            {"unit": 4, "title": "Trees & Binary Trees", "hours": 7, "contents": "BST, tree traversals, AVL trees, m-way search trees, B-trees, B+ trees."},
            {"unit": 5, "title": "Graphs & Applications", "hours": 6, "contents": "Adjacency matrix/list, BFS, DFS, topological sorting, minimum spanning trees."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Data Structures and Algorithms, Aho, Hopcroft, Ullman."}
        ]
    },
    {
        "semester": 3,
        "subject_code": "UNCSLM204",
        "subject_name": "Computer Architecture",
        "category": "MDM1",
        "credits": 2,
        "objectives": ["Design principles of digital computing systems and subsystems."],
        "outcomes": [
            {"co": "CO1", "text": "Describe functional units, bus structure, and instruction cycles."},
            {"co": "CO2", "text": "Understand binary arithmetic and control unit execution."},
            {"co": "CO3", "text": "Apply I/O interfacing, interrupts, and memory technologies."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Computer Technology", "hours": 8, "contents": "Instruction set architecture (ISA), bus arbitration, processor organization, addressing modes."},
            {"unit": 2, "title": "Arithmetic and Control Unit", "hours": 8, "contents": "Carry look-ahead adders, instruction cycle, subcycles, micro-operations."},
            {"unit": 3, "title": "Input / Output and Memory Design", "hours": 9, "contents": "Peripheral interfaces, interrupts, serial communication, RAM technologies."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Computer System Architecture, M. Morris Mano."}
        ]
    },
    {
        "semester": 3,
        "subject_code": "UNMBL221",
        "subject_name": "Engineering Economics and Industrial Management",
        "category": "EEMC1",
        "credits": 2,
        "objectives": ["Micro & macro economics, management functions, marketing, finance."],
        "outcomes": [
            {"co": "CO1", "text": "Remember basic concepts of microeconomics and demand elasticity."},
            {"co": "CO2", "text": "Understand macroeconomics, inflation, and government fiscal policy."},
            {"co": "CO3", "text": "Analyze functions of management (planning, organizing, controlling)."},
            {"co": "CO4", "text": "Design marketing strategies and marketing mix."},
            {"co": "CO5", "text": "Evaluate sources of finance and ratio analysis."}
        ],
        "units": [
            {"unit": 1, "title": "Demand & Market Structures", "hours": 7, "contents": "Demand elasticity, production factors, perfect competition, monopoly, depreciation."},
            {"unit": 2, "title": "Macroeconomics & Banking", "hours": 6, "contents": "Commercial banks, inflation, taxes, privatization, monetary policy."},
            {"unit": 3, "title": "Management Fundamentals", "hours": 5, "contents": "Planning, organizing, directing, controlling, principles of management."},
            {"unit": 4, "title": "Marketing Management", "hours": 7, "contents": "Marketing mix, product life cycle, pricing strategies, distribution channels."},
            {"unit": 5, "title": "Financial Management", "hours": 5, "contents": "Sources of financing, ratio analysis, time value of money."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Modern Economic Theory, K. K. Dewett."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNBSL202",
        "subject_name": "Transform and Numerical Method",
        "category": "PCC4",
        "credits": 4,
        "objectives": ["Laplace transform, Z-transform, numerical solutions of algebraic and differential equations."],
        "outcomes": [
            {"co": "CO1", "text": "Understand Laplace transform and apply to ODEs/PDEs."},
            {"co": "CO2", "text": "Understand Z-transform and apply to difference equations."},
            {"co": "CO3", "text": "Solve algebraic equations using Bisection, Newton-Raphson, Gauss-Seidel."},
            {"co": "CO4", "text": "Solve ODEs using Euler, Runge-Kutta, and Milne methods."}
        ],
        "units": [
            {"unit": 1, "title": "Laplace Transforms", "hours": 12, "contents": "Properties, transforms of derivatives/integrals, inverse Laplace, convolution, solving ODEs/PDEs."},
            {"unit": 2, "title": "Z-Transforms", "hours": 12, "contents": "Properties, inverse Z-transform, convolution theorem, difference equations."},
            {"unit": 3, "title": "Numerical Methods I", "hours": 12, "contents": "Bisection, False Position, Newton-Raphson, Gauss-Seidel, Crout, Jacobi methods."},
            {"unit": 4, "title": "Numerical Methods II", "hours": 12, "contents": "Taylor series, Runge-Kutta 4th order, Euler modified, Milne's predictor-corrector."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Higher Engineering Mathematics, B. S. Grewal."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNAIL201 / UNAIP201",
        "subject_name": "Machine Learning Algorithm",
        "category": "PCC5",
        "credits": 4,
        "objectives": ["Supervised learning, model evaluation, SVM, KNN, unsupervised clustering."],
        "outcomes": [
            {"co": "CO1", "text": "Describe principles of learning theory and hypothesis space."},
            {"co": "CO2", "text": "Apply supervised regression and decision tree algorithms."},
            {"co": "CO3", "text": "Evaluate model performance using cross-validation and probabilistic learning."},
            {"co": "CO4", "text": "Apply SVM, KNN, and ensemble learning methods."},
            {"co": "CO5", "text": "Apply unsupervised clustering (K-Means, DBSCAN, GMM)."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Machine Learning", "hours": 6, "contents": "Types of ML, hypothesis space, bias-variance tradeoff, well-posed problem."},
            {"unit": 2, "title": "Supervised Learning", "hours": 8, "contents": "Linear/Logistic regression, gradient descent, decision trees (Entropy, Information Gain)."},
            {"unit": 3, "title": "Modelling and Evaluation", "hours": 8, "contents": "Overfitting, pruning, cross-validation, Bayes theorem, Naive Bayes classifier."},
            {"unit": 4, "title": "Popular ML Algorithms", "hours": 6, "contents": "SVM, KNN, computational learning theory, PAC model, VC dimension, Ensembles."},
            {"unit": 5, "title": "Unsupervised Learning", "hours": 6, "contents": "Clustering methods, K-Means, DBSCAN, Gaussian Mixture Models, association rules."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Machine Learning, Tom Mitchell, McGraw Hill."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNITLM207",
        "subject_name": "Software Engineering",
        "category": "MDM2",
        "credits": 2,
        "objectives": ["Process models, requirements engineering, UML design, testing strategies."],
        "outcomes": [
            {"co": "CO1", "text": "Understand evolving role of software and process models."},
            {"co": "CO2", "text": "Distinguish functional and non-functional requirements in SRS."},
            {"co": "CO3", "text": "Create architectural designs using UML diagrams."},
            {"co": "CO4", "text": "Assess software quality using process and product metrics."},
            {"co": "CO5", "text": "Design and execute black-box and white-box test strategies."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Software Engineering", "hours": 6, "contents": "Waterfall, incremental, evolutionary, agile process models, CMMI."},
            {"unit": 2, "title": "Software Requirements", "hours": 6, "contents": "SRS, feasibility studies, elicitation, validation, data & object models."},
            {"unit": 3, "title": "Design Engineering", "hours": 6, "contents": "Architectural styles, UML class, sequence, use case, component diagrams."},
            {"unit": 4, "title": "Metrics for Process and Products", "hours": 6, "contents": "Software measurement, quality metrics, risk management (RMMM)."},
            {"unit": 5, "title": "Testing Strategies", "hours": 6, "contents": "Black-box, white-box, unit, integration, validation testing, debugging."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Software Engineering: A Practitioner's Approach, Roger S. Pressman."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNITL203 / UNITP203",
        "subject_name": "Web Development",
        "category": "VSEC3",
        "credits": 2,
        "objectives": ["Principles of web designing, HTML5, CSS3, responsive page layout."],
        "outcomes": [
            {"co": "CO1", "text": "Explain basic principles of web designing."},
            {"co": "CO2", "text": "Implement basic tags and structure in HTML5."},
            {"co": "CO3", "text": "Design forms, tables, and multimedia web pages."},
            {"co": "CO4", "text": "Apply CSS box model, selectors, and responsive layouts."}
        ],
        "units": [
            {"unit": 1, "title": "Web Design Principles", "hours": 3, "contents": "Planning process, golden rules of web design, navigation bar, home page layout."},
            {"unit": 2, "title": "Introduction to HTML", "hours": 3, "contents": "HTML documents, head, body, headings, paragraphs, lists, links."},
            {"unit": 3, "title": "Elements of HTML", "hours": 4, "contents": "Tables, frames, multimedia, images, forms, input controls."},
            {"unit": 4, "title": "Cascading Style Sheets (CSS)", "hours": 4, "contents": "CSS properties, selectors, fonts, colors, CSS Box Model (border, margin, padding)."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "HTML5 and CSS3 All-in-One For Dummies, Andy Harris."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNAIL205 / UNAIP205",
        "subject_name": "Data Preprocessing",
        "category": "VSEC3",
        "credits": 2,
        "objectives": ["Data cleaning, missing values, normalization, dimensionality reduction."],
        "outcomes": [
            {"co": "CO1", "text": "Understand data distributions using statistical tools."},
            {"co": "CO2", "text": "Apply techniques for handling missing and noisy data."},
            {"co": "CO3", "text": "Perform dimensionality reduction (PCA) and clustering."},
            {"co": "CO4", "text": "Apply feature scaling and categorical encoding."},
            {"co": "CO5", "text": "Build complete data preprocessing pipelines on real datasets."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Data Preprocessing", "hours": 3, "contents": "Need, data quality attributes, steps, libraries used (Pandas, NumPy)."},
            {"unit": 2, "title": "Data Cleaning", "hours": 3, "contents": "Handling missing values, imputation, outlier detection, data smoothing."},
            {"unit": 3, "title": "Data Integration & Reduction", "hours": 3, "contents": "Schema integration, PCA, sampling, discretization, clustering."},
            {"unit": 4, "title": "Data Transformation", "hours": 3, "contents": "One-hot encoding, label encoding, standard scaling, min-max normalization, binarization."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Data Preprocessing in Data Mining, Salvador Garcia, Springer."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNITL204 / UNITP204",
        "subject_name": "Principles of Object Oriented Programming",
        "category": "VSEC3",
        "credits": 2,
        "objectives": ["C++ OOP paradigm, classes, objects, inheritance, polymorphism."],
        "outcomes": [
            {"co": "CO1", "text": "Articulate OOP principles using C++."},
            {"co": "CO2", "text": "Apply datatypes, operators, and control structures."},
            {"co": "CO3", "text": "Design classes, objects, and constructors."},
            {"co": "CO4", "text": "Apply single, multiple, and hierarchical inheritance."},
            {"co": "CO5", "text": "Demonstrate function and operator overloading."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to OOP in C++", "hours": 3, "contents": "OOP paradigm, encapsulation, abstraction, syntax, tokens."},
            {"unit": 2, "title": "Expressions & Control", "hours": 2, "contents": "Dynamic initialization, reference variables, control loops."},
            {"unit": 3, "title": "Classes and Objects", "hours": 4, "contents": "Class definition, access control, scope resolution, constructors/destructors."},
            {"unit": 4, "title": "Inheritance", "hours": 4, "contents": "Single, multilevel, hierarchical, hybrid inheritance, friend functions."},
            {"unit": 5, "title": "Polymorphism", "hours": 3, "contents": "Function overloading, operator overloading, virtual functions."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Object Oriented Programming with C++, E. Balagurusamy."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNDIL203 / UNDIP203",
        "subject_name": "Security in IoT",
        "category": "VSEC3",
        "credits": 2,
        "objectives": ["IoT security architecture, cryptography, access management, cloud security."],
        "outcomes": [
            {"co": "CO1", "text": "Understand fundamental security threats in IoT systems."},
            {"co": "CO2", "text": "Demonstrate hardware architecture and device authentication."},
            {"co": "CO3", "text": "Analyze IoT protocols and cryptographic controls."},
            {"co": "CO4", "text": "Protect network connections between IoT nodes and backends."},
            {"co": "CO5", "text": "Demonstrate identity, access management, and cloud IoT security."}
        ],
        "units": [
            {"unit": 1, "title": "Securing IoT", "hours": 2, "contents": "Security requirements, vulnerabilities, threats to access control and privacy."},
            {"unit": 2, "title": "Cryptographic Fundamentals for IoT", "hours": 3, "contents": "Symmetric/asymmetric encryption, hashing, digital signatures, key management."},
            {"unit": 3, "title": "Identity & Access Management (IAM)", "hours": 2, "contents": "Authentication credentials, publish-subscribe schemes, access control."},
            {"unit": 4, "title": "Privacy Preservation for IoT", "hours": 3, "contents": "Data dissemination, location privacy, participatory sensing."},
            {"unit": 5, "title": "Cloud Security for IoT", "hours": 3, "contents": "Cloud IoT security controls, enterprise cloud architecture, secure messaging."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "IoT Security: Practical Guide Book, David Etter."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNHUL216 / UNHUP216",
        "subject_name": "Aptitude and Employability skill",
        "category": "AEC2",
        "credits": 2,
        "objectives": ["Quantitative reasoning, logical deduction, data interpretation, verbal aptitude."],
        "outcomes": [
            {"co": "CO1", "text": "Solve distance, directions, series, and coding-decoding problems."},
            {"co": "CO2", "text": "Analyze clock, calendar, non-verbal reasoning, and rankings."},
            {"co": "CO3", "text": "Solve seating arrangements, puzzles, and data sufficiency."},
            {"co": "CO4", "text": "Master grammar, parts of speech, and reading comprehension."},
            {"co": "CO5", "text": "Perform sentence arrangement and cloze tests."}
        ],
        "units": [
            {"unit": 1, "title": "Logical Deductions & Relations", "hours": 5, "contents": "Distance & direction, analogies, syllogism, coding/decoding, blood relations."},
            {"unit": 2, "title": "Non-Verbal & Analytical Reasoning", "hours": 8, "contents": "Clock & calendar, dice & cubes, ranking tests, pattern recognition."},
            {"unit": 3, "title": "Seating & Data Interpretation", "hours": 6, "contents": "Circular/linear seating, multi-variable puzzles, DI (charts, graphs)."},
            {"unit": 4, "title": "Verbal English Foundations", "hours": 6, "contents": "Subject-verb agreement, tenses, reading comprehension, cloze tests."},
            {"unit": 5, "title": "Sentence Construction & Logic", "hours": 5, "contents": "Sentence completion, sentence rearrangement, error spotting."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Logical Reasoning, R. S. Aggarwal, S. Chand."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNHUL203",
        "subject_name": "Entrepreneurship Development Practices",
        "category": "EEMC2",
        "credits": 2,
        "objectives": ["Ideation, Lean Canvas, business model validation, startup legalities."],
        "outcomes": [
            {"co": "CO1", "text": "Identify problem statements with startup potential."},
            {"co": "CO2", "text": "Identify specific customer segments for target solutions."},
            {"co": "CO3", "text": "Construct Lean Canvas for startup business models."},
            {"co": "CO4", "text": "Prepare business plan pitches for investors."},
            {"co": "CO5", "text": "Understand legal compliance and business entity structures."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Entrepreneurship", "hours": 4, "contents": "TRL levels, ideation, design thinking, business strategies."},
            {"unit": 2, "title": "Product Development Framework", "hours": 5, "contents": "Empathize, define, ideate, prototype, test."},
            {"unit": 3, "title": "Business Model Canvas", "hours": 4, "contents": "Customer segments, value proposition, channels, revenue streams, cost structure."},
            {"unit": 4, "title": "Types of Companies & Legal Compliances", "hours": 4, "contents": "Proprietorship, partnership, LLP, Pvt Ltd, startup regulations."},
            {"unit": 5, "title": "Case Studies & Pitching", "hours": 5, "contents": "Startup case studies, pitch decks, investor metrics, risk analysis."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Entrepreneurship, Hisrich & Peters, Tata McGraw-Hill."}
        ]
    },
    {
        "semester": 4,
        "subject_code": "UNHUL204",
        "subject_name": "Universal Human Values 2: Understanding Harmony",
        "category": "VEC2",
        "credits": 2,
        "objectives": ["Self-exploration, harmony in human being, family, society, and nature."],
        "outcomes": [
            {"co": "CO1", "text": "Gain self-awareness and understanding of human aspirations."},
            {"co": "CO2", "text": "Understand harmony in the human being ('I' and Body)."},
            {"co": "CO3", "text": "Understand trust, respect, and harmony in human relationships."},
            {"co": "CO4", "text": "Recognize interconnectedness and mutual fulfillment in nature."},
            {"co": "CO5", "text": "Apply holistic human values in professional ethics."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Value Education", "hours": 8, "contents": "Continuous happiness, prosperity, right understanding, self-exploration."},
            {"unit": 2, "title": "Harmony in the Human Being", "hours": 8, "contents": "Sentient 'I' vs material 'Body', needs of Self vs Body, activities of 'I'."},
            {"unit": 3, "title": "Harmony in Family & Society", "hours": 8, "contents": "Values in relationships, trust, respect, affection, universal human order."},
            {"unit": 4, "title": "Harmony in Nature", "hours": 8, "contents": "Four orders of nature, interconnectedness, mutual fulfillment, co-existence."},
            {"unit": 5, "title": "Professional Ethics & Universal Order", "hours": 8, "contents": "Ethical human conduct, humanistic education, transition strategy."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Human Values and Professional Ethics, R. R. Gaur, R. Sangal, G. P. Bagaria."}
        ]
    },
    {
        "semester": 5,
        "subject_code": "UNCSL301",
        "subject_name": "Formal Language and Automata",
        "category": "PCC7",
        "credits": 3,
        "objectives": ["Finite automata, regular expressions, context free grammars, pushdown automata, Turing machines."],
        "outcomes": [
            {"co": "CO1", "text": "Understand abstract machines and language recognition."},
            {"co": "CO2", "text": "Apply regular expressions and finite automata equivalence."},
            {"co": "CO3", "text": "Design context free grammars and parse trees."},
            {"co": "CO4", "text": "Analyze pushdown automata and equivalence to CFGs."},
            {"co": "CO5", "text": "Solve problems using Turing machines and undecidability."}
        ],
        "units": [
            {"unit": 1, "title": "Finite Automata", "hours": 7, "contents": "DFA, NDFA, epsilon-moves, equivalence of NFA and DFA, minimization."},
            {"unit": 2, "title": "Regular Expressions", "hours": 7, "contents": "Regular expressions, pumping lemma for regular languages, closure properties."},
            {"unit": 3, "title": "Context-Free Grammars", "hours": 7, "contents": "CFG, derivations, parse trees, ambiguity, Chomsky normal form."},
            {"unit": 4, "title": "Pushdown Automata", "hours": 7, "contents": "PDA definition, instantaneous descriptions, deterministic PDA, CFG to PDA conversion."},
            {"unit": 5, "title": "Turing Machines & Undecidability", "hours": 7, "contents": "Turing machine models, multi-tape TMs, halting problem, Church-Turing thesis."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Introduction to Automata Theory, Languages and Computation, Hopcroft, Motwani, Ullman."}
        ]
    },
    {
        "semester": 5,
        "subject_code": "UNCSL304",
        "subject_name": "Operating System",
        "category": "PCC8",
        "credits": 3,
        "objectives": ["Processes, CPU scheduling, synchronization, deadlock, memory management, file systems."],
        "outcomes": [
            {"co": "CO1", "text": "Identify OS architecture, system calls, and structure."},
            {"co": "CO2", "text": "Analyze process scheduling algorithms (FCFS, SJF, RR)."},
            {"co": "CO3", "text": "Solve synchronization problems using semaphores and monitors."},
            {"co": "CO4", "text": "Manage deadlocks through prevention, avoidance, and recovery."},
            {"co": "CO5", "text": "Analyze paging, segmentation, virtual memory, and file systems."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Operating Systems", "hours": 7, "contents": "Evolution, OS services, system calls, OS structures."},
            {"unit": 2, "title": "Process & Scheduling", "hours": 7, "contents": "PCB, scheduling algorithms (FCFS, SJF, Round Robin, SRTF), threads."},
            {"unit": 3, "title": "Process Synchronization", "hours": 7, "contents": "Critical section, Peterson's algorithm, semaphores, classic synchronization problems."},
            {"unit": 4, "title": "Deadlocks & File Systems", "hours": 7, "contents": "Deadlock characterization, Banker's algorithm, detection/recovery, disk scheduling."},
            {"unit": 5, "title": "Memory Management", "hours": 7, "contents": "Paging, segmentation, demand paging, page replacement (FIFO, LRU, Optimal), thrashing."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Operating System Concepts, Silberschatz, Galvin, Gagne."}
        ]
    },
    {
        "semester": 5,
        "subject_code": "UNITL201 / UNITP201",
        "subject_name": "Object Oriented Programming",
        "category": "PEC1",
        "credits": 4,
        "objectives": ["C++ object-oriented design, operator overloading, templates, file streams."],
        "outcomes": [
            {"co": "CO1", "text": "Master C++ syntax, control structures, and references."},
            {"co": "CO2", "text": "Design modular classes, objects, and constructors."},
            {"co": "CO3", "text": "Apply operator overloading and inheritance."},
            {"co": "CO4", "text": "Use virtual functions and runtime polymorphism."},
            {"co": "CO5", "text": "Implement file streams, templates, and exception handling."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to OOP", "hours": 8, "contents": "OOP paradigms, classes, references, inline functions, namespaces."},
            {"unit": 2, "title": "Objects & Constructors", "hours": 8, "contents": "Copy constructors, parameterized constructors, static members, object arrays."},
            {"unit": 3, "title": "Overloading & Inheritance", "hours": 8, "contents": "Unary/binary operator overloading, base/derived classes, access specifiers."},
            {"unit": 4, "title": "Pointers & Virtual Functions", "hours": 8, "contents": "this pointer, virtual functions, abstract classes, dynamic binding."},
            {"unit": 5, "title": "Streams, Templates & Exceptions", "hours": 8, "contents": "File I/O streams, function/class templates, try-catch-throw."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Object Oriented Programming in C++, Robert Lafore."}
        ]
    },
    {
        "semester": 5,
        "subject_code": "UNAIL311 / UNAIP311",
        "subject_name": "Data Warehousing & ETL",
        "category": "PEC1",
        "credits": 4,
        "objectives": ["Data warehouse architectures, dimensional modeling, ETL pipelines, OLAP."],
        "outcomes": [
            {"co": "CO1", "text": "Understand architecture and components of Data Warehouses."},
            {"co": "CO2", "text": "Design Star and Snowflake dimensional schemas."},
            {"co": "CO3", "text": "Implement ETL pipelines using Spark, SQL, and Python."},
            {"co": "CO4", "text": "Analyze OLAP cubes (ROLAP, MOLAP, HOLAP)."},
            {"co": "CO5", "text": "Implement real-time data warehousing and optimization."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Data Warehousing", "hours": 7, "contents": "Components, operational vs analytical data, data warehouse lifecycle."},
            {"unit": 2, "title": "Architecture & Dimensional Modeling", "hours": 8, "contents": "Star schema, Snowflake schema, fact tables, dimension tables, Data Marts, ODS."},
            {"unit": 3, "title": "ETL Processes & Pipelines", "hours": 8, "contents": "Extraction, transformation, loading, ETL tools (Spark, Scala), data validation, logging."},
            {"unit": 4, "title": "OLAP & Multidimensional Databases", "hours": 7, "contents": "ROLAP, MOLAP, HOLAP, drill-down, roll-up, slice & dice, SQL OLAP features."},
            {"unit": 5, "title": "Optimization & Real-Time Analytics", "hours": 8, "contents": "Cube computation, query optimization, indexing, data mesh, streaming ETL."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "The Data Warehouse Toolkit, Ralph Kimball & Margy Ross."}
        ]
    },
    {
        "semester": 5,
        "subject_code": "UNDIL317 / UNDIP317",
        "subject_name": "Application of Internet of Things in Robotics",
        "category": "PEC1",
        "credits": 4,
        "objectives": ["IoT-enabled robotics, sensor integration, robotic communication, edge processing."],
        "outcomes": [
            {"co": "CO1", "text": "Integrate IoT technologies with robotic systems."},
            {"co": "CO2", "text": "Interface sensors (LIDAR, IMU, ultrasonic) with robot controllers."},
            {"co": "CO3", "text": "Apply IoT communication protocols (MQTT, CoAP, Zigbee) in robotics."},
            {"co": "CO4", "text": "Deploy robotics in Industry 4.0 and medical automation."},
            {"co": "CO5", "text": "Evaluate security, privacy, and future trends in IoT robotics."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to IoT and Robotics", "hours": 8, "contents": "Architecture, microcontrollers, robotic actuators, remote monitoring."},
            {"unit": 2, "title": "Sensor Integration in Robotics", "hours": 8, "contents": "Ultrasonic, IR, cameras, IMUs, LIDAR, sensor fusion, edge computing."},
            {"unit": 3, "title": "Communication Protocols & Cloud", "hours": 8, "contents": "MQTT, CoAP, Zigbee, low-power telemetry, cloud-based fleet monitoring."},
            {"unit": 4, "title": "Industry 4.0 & Healthcare Robotics", "hours": 8, "contents": "Cobots, smart factories, surgical robots, teleoperation, rehabilitation."},
            {"unit": 5, "title": "Security, Privacy & Future Trends", "hours": 8, "contents": "Autonomous vehicles, drone swarms, encryption, safety protocols."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Internet of Things: Architecture and Design Principles, Rajkumar Buyya."}
        ]
    },
    {
        "semester": 5,
        "subject_code": "UNCSL311 / UNCSP311",
        "subject_name": "Unstructured Database Management System",
        "category": "PEC1",
        "credits": 4,
        "objectives": ["NoSQL architectures, MongoDB, Cassandra, Neo4j, document/graph modeling."],
        "outcomes": [
            {"co": "CO1", "text": "Understand characteristics of semi-structured and unstructured data."},
            {"co": "CO2", "text": "Compare NoSQL categories (document, key-value, column, graph) with RDBMS."},
            {"co": "CO3", "text": "Design scalable column-family models in Apache Cassandra."},
            {"co": "CO4", "text": "Execute CRUD operations, indexing, and aggregations in MongoDB."},
            {"co": "CO5", "text": "Model graph databases and traverse nodes and edges in Neo4j."}
        ],
        "units": [
            {"unit": 1, "title": "Fundamentals of Unstructured Data", "hours": 7, "contents": "Structured vs unstructured data, JSON, XML, challenges in web-scale storage."},
            {"unit": 2, "title": "NoSQL Architectures", "hours": 9, "contents": "CAP theorem, BASE properties, data modeling comparison with RDBMS."},
            {"unit": 3, "title": "Cassandra Architecture", "hours": 7, "contents": "Distributed ring, peer-to-peer, CQL, tunable consistency, partitions."},
            {"unit": 4, "title": "MongoDB Architecture", "hours": 8, "contents": "BSON documents, collections, CRUD operations, indexing, aggregation framework."},
            {"unit": 5, "title": "Graph Databases & Neo4j", "hours": 8, "contents": "Property graphs, nodes, edges, labels, Cypher query language, mutations."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "MongoDB: The Definitive Guide, Kristina Chodorow, O'Reilly."}
        ]
    },
    {
        "semester": 5,
        "subject_code": "UNCSLM308 / UNCSPM308",
        "subject_name": "Relational Database",
        "category": "MDM3",
        "credits": 4,
        "objectives": ["Relational model, SQL DDL/DML, normalization, transaction ACID properties."],
        "outcomes": [
            {"co": "CO1", "text": "Understand relational database models and ER diagrams."},
            {"co": "CO2", "text": "Write complex SQL queries, joins, and subqueries."},
            {"co": "CO3", "text": "Normalize schemas up to BCNF using functional dependencies."},
            {"co": "CO4", "text": "Evaluate transactions, concurrency control, and 2-phase locking."},
            {"co": "CO5", "text": "Apply indexing and hashing for query optimization."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to DBMS", "hours": 5, "contents": "ER model, primary/foreign keys, integrity constraints, schemas."},
            {"unit": 2, "title": "SQL Concepts", "hours": 9, "contents": "DDL, DML, DCL, aggregate functions, joins (inner, outer), nested subqueries, views."},
            {"unit": 3, "title": "Functional Dependency & Normalization", "hours": 8, "contents": "FDs, closures, 1NF, 2NF, 3NF, BCNF decomposition."},
            {"unit": 4, "title": "Transaction Management", "hours": 8, "contents": "ACID properties, serializability, 2PL, deadlock, rollback, savepoints."},
            {"unit": 5, "title": "Indexing & Query Optimization", "hours": 5, "contents": "B-trees, B+ trees, hash indexing, query cost evaluation."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Database System Concepts, Silberschatz, Korth, Sudarshan."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNITL306 / UNITP306",
        "subject_name": "Mobile Application Development",
        "category": "PEC2",
        "credits": 4,
        "objectives": ["Android architecture, UI layout, SQLite storage, APIs, deployment."],
        "outcomes": [
            {"co": "CO1", "text": "Develop Android applications using core SDK components."},
            {"co": "CO2", "text": "Implement activities, services, intents, and broadcast receivers."},
            {"co": "CO3", "text": "Design responsive UI layouts and widgets."},
            {"co": "CO4", "text": "Persist data using SQLite and Room databases."},
            {"co": "CO5", "text": "Publish and deploy Android applications to Play Store."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Android", "hours": 8, "contents": "Android platform, SDK, application anatomy, AndroidManifest.xml."},
            {"unit": 2, "title": "Application Design Essentials", "hours": 8, "contents": "Activities, lifecycle, intents, intent filters, permissions."},
            {"unit": 3, "title": "UI Design & Controls", "hours": 8, "contents": "Layouts (Constraint, Linear, Relative), buttons, textviews, animations."},
            {"unit": 4, "title": "Testing & Resource Management", "hours": 8, "contents": "Fragments, SharedPreferences, localization, testing APKs."},
            {"unit": 5, "title": "Data Storage & APIs", "hours": 8, "contents": "SQLite database, Content Providers, REST networking, APK signing."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Beginning Android 4 Application Development, Wei-Ming Lee."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNAIL313 / UNAIP313",
        "subject_name": "Predictive Modeling & Analytics",
        "category": "PEC2",
        "credits": 4,
        "objectives": ["Regression modeling, logistic models, decision trees, time series ARIMA."],
        "outcomes": [
            {"co": "CO1", "text": "Apply predictive modeling techniques and linear regression."},
            {"co": "CO2", "text": "Estimate parameters using Maximum Likelihood Estimation."},
            {"co": "CO3", "text": "Analyze decision trees (CHAID, CART) on unstructured data."},
            {"co": "CO4", "text": "Forecast trends using ARIMA and exponential smoothing."},
            {"co": "CO5", "text": "Interpret model explanations using SHAP and LIME."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Predictive Modeling", "hours": 9, "contents": "Analytics in decision making, simple & multiple regression, interaction terms."},
            {"unit": 2, "title": "Logistic Regression", "hours": 9, "contents": "Discrete choice models, MLE, odds ratio, diagnostics, ROC curves."},
            {"unit": 3, "title": "Decision Trees & Unstructured Data", "hours": 9, "contents": "CHAID, CART algorithms, unstructured text feature extraction."},
            {"unit": 4, "title": "Forecasting & Time Series", "hours": 9, "contents": "Exponential smoothing, AR, MA, ARMA, ARIMA models, stationarity."},
            {"unit": 5, "title": "Model Tuning & Deployment", "hours": 9, "contents": "Hyperparameter tuning, cross validation, SHAP, LIME, API deployment."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Modeling Techniques in Predictive Analytics, Thomas W. Miller."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNCSL316 / UNCSP316",
        "subject_name": "Blockchain Technology",
        "category": "PEC2",
        "credits": 4,
        "objectives": ["Distributed ledgers, consensus algorithms, Ethereum smart contracts, Hyperledger."],
        "outcomes": [
            {"co": "CO1", "text": "Understand cryptographic foundations of blockchain and blocks."},
            {"co": "CO2", "text": "Analyze peer-to-peer network consensus and Merkle Patricia trees."},
            {"co": "CO3", "text": "Demonstrate Bitcoin mining and Hyperledger Fabric architecture."},
            {"co": "CO4", "text": "Evaluate PoW, PoS, gas limits, and smart contract security."},
            {"co": "CO5", "text": "Design decentralized applications (DApps) for industry use cases."}
        ],
        "units": [
            {"unit": 1, "title": "Fundamentals of Blockchain", "hours": 7, "contents": "Distributed computing, blocks, transactions, digital signatures, hashing, asymmetric keys."},
            {"unit": 2, "title": "Blockchain Networks & Consensus", "hours": 7, "contents": "P2P systems, distributed consensus, Merkle tree, forks (soft/hard), private vs public."},
            {"unit": 3, "title": "Bitcoin & Hyperledger", "hours": 7, "contents": "Bitcoin protocol, EVM, double-spend problem, Hyperledger Fabric & Composer."},
            {"unit": 4, "title": "Consensus & Smart Contracts", "hours": 7, "contents": "PoW, PoS, Proof of Burn, difficulty adjustment, Solidity smart contracts, DAO."},
            {"unit": 5, "title": "Regulation & Industry Applications", "hours": 7, "contents": "Crypto exchanges, IoT integration, supply chain tracking, medical records."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Blockchain Technology: Concepts and Applications, Kumar Saurabh."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNECL310 / UNECP310",
        "subject_name": "Brain Machine Interface",
        "category": "PEC2",
        "credits": 4,
        "objectives": ["Brain-computer interfaces, EEG signal acquisition, feature extraction, ML classifiers."],
        "outcomes": [
            {"co": "CO1", "text": "Comprehend brain signal acquisition hardware (EEG, ECoG, fMRI)."},
            {"co": "CO2", "text": "Identify brain activation patterns (ERD, P300, visual evoked potentials)."},
            {"co": "CO3", "text": "Apply spatial filtering and feature extraction (PCA, ICA)."},
            {"co": "CO4", "text": "Train ML models (SVM, CNN) to decode neural intentions."},
            {"co": "CO5", "text": "Design prosthetic and neuro-rehabilitation BMI systems."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to BMI", "hours": 8, "contents": "Invasive vs non-invasive BMI, monitoring hardware, EEG electrodes, signal quality."},
            {"unit": 2, "title": "Brain Activation", "hours": 8, "contents": "Mu rhythms, motor imagery, P300, slow cortical potentials, cognitive tasks."},
            {"unit": 3, "title": "Feature Extraction Methods", "hours": 8, "contents": "Time/frequency domain, wavelets, PCA, ICA, artifact removal."},
            {"unit": 4, "title": "Machine Learning for BMI", "hours": 8, "contents": "Linear classifiers, SVM, Multilayer neural nets, CNN for EEG signal decoding."},
            {"unit": 5, "title": "Applications & Ethics", "hours": 8, "contents": "Prosthetic arm control, P300 mind speller, neuro-gaming, clinical neuroethics."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Brain-Computer Interfacing: An Introduction, Rajesh P. N. Rao."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNCSL315 / UNCSP315",
        "subject_name": "User Interface Design and User Experience",
        "category": "PEC2",
        "credits": 4,
        "objectives": ["User-centered design, UI prototyping, wireframing, usability heuristics."],
        "outcomes": [
            {"co": "CO1", "text": "Understand UI principles and human-computer interaction history."},
            {"co": "CO2", "text": "Conduct user research, personas, and user journey mapping."},
            {"co": "CO3", "text": "Create design systems, typography, and component hierarchies."},
            {"co": "CO4", "text": "Build responsive high-fidelity wireframes in Figma."},
            {"co": "CO5", "text": "Conduct usability testing and accessibility audits (WCAG)."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to UI Design", "hours": 9, "contents": "HCI fundamentals, graphical user interfaces, direct manipulation."},
            {"unit": 2, "title": "User Centered Design Process", "hours": 10, "contents": "Task-centered approaches, usability engineering, MVC framework, design rationale."},
            {"unit": 3, "title": "Navigation & Interface Components", "hours": 10, "contents": "Menus, dialogs, form controls, visual communication, layout grids."},
            {"unit": 4, "title": "Prototyping & Responsive Design", "hours": 10, "contents": "Personas, low/high-fidelity wireframes, mobile vs desktop layouts, design systems."},
            {"unit": 5, "title": "Case Studies & Modern Tools", "hours": 6, "contents": "Figma, Adobe XD, microinteractions, animations, WCAG accessibility."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "The Essential Guide to User Interface Design, Wilbert O. Galitz."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNITL408",
        "subject_name": "DevOps: Software Development & IT Operations",
        "category": "PEC3",
        "credits": 4,
        "objectives": ["CI/CD pipelines, Git version control, Docker containers, Kubernetes, Ansible."],
        "outcomes": [
            {"co": "CO5", "text": "Understand benefits of DevOps culture and agile integration."},
            {"co": "CO6", "text": "Manage repositories, branching, and PR workflows with Git."},
            {"co": "CO7", "text": "Automate infrastructure as code using Ansible and playbooks."},
            {"co": "CO8", "text": "Containerize microservices using Docker and orchestration."},
            {"co": "CO9", "text": "Build continuous delivery pipelines with Jenkins and Splunk."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to DevOps", "hours": 6, "contents": "SDLC, Agile, ITIL, DevOps lifecycle, JIRA integration."},
            {"unit": 2, "title": "Version Control Systems", "hours": 6, "contents": "Git CLI, branching strategies, commit history, pull requests, merge conflicts."},
            {"unit": 3, "title": "Configuration Management", "hours": 8, "contents": "Push vs pull models, Ansible architecture, inventory, YAML playbooks."},
            {"unit": 4, "title": "Containerization & Orchestration", "hours": 8, "contents": "Dockerfiles, images, Docker Hub, Docker Compose, Kubernetes overview."},
            {"unit": 5, "title": "CI/CD & Continuous Monitoring", "hours": 6, "contents": "Jenkins pipelines, automated testing, Splunk log monitoring, alerts."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "The DevOps Handbook, Gene Kim, Jez Humble, Patrick Debois."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNAIL315",
        "subject_name": "Business Intelligence",
        "category": "PEC3",
        "credits": 4,
        "objectives": ["BI architecture, ETL workflows, enterprise dashboards, KPI tracking."],
        "outcomes": [
            {"co": "CO1", "text": "Understand BI architecture and decision support systems."},
            {"co": "CO2", "text": "Utilize data analytics tools (Excel, R) for business decision making."},
            {"co": "CO3", "text": "Design executive dashboards and composite visualizations."},
            {"co": "CO4", "text": "Define and track business KPIs on performance scorecards."},
            {"co": "CO5", "text": "Apply OLAP cubes and explore modern cloud BI tools."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Business Intelligence", "hours": 7, "contents": "BI concept, architecture, CRM analysis, Balanced Scorecard, decision modeling."},
            {"unit": 2, "title": "Data Science in BI", "hours": 8, "contents": "Segmentation, classification, regression for business scenarios."},
            {"unit": 3, "title": "Dashboard Design & Visualization", "hours": 8, "contents": "Visual hierarchy, dashboard layouts, basic and composite charts."},
            {"unit": 4, "title": "Performance Dashboards", "hours": 7, "contents": "KPI definition, monitoring, enterprise scorecard design, common pitfalls."},
            {"unit": 5, "title": "Excel Modeling & OLAP Cubes", "hours": 8, "contents": "Pivot cubes, multidimensional metrics, emerging cloud BI trends."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Decision Support and Business Intelligence Systems, Efraim Turban."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNITL409",
        "subject_name": "Information Security and Cryptography",
        "category": "PEC3",
        "credits": 4,
        "objectives": ["Symmetric/asymmetric ciphers, public key infrastructure, network security, cyber laws."],
        "outcomes": [
            {"co": "CO1", "text": "Map information security concepts in real-time data transfers."},
            {"co": "CO2", "text": "Implement AES, Blowfish, and Elliptic Curve Cryptosystems."},
            {"co": "CO3", "text": "Understand X.509 certificates and PKI authentication."},
            {"co": "CO4", "text": "Evaluate email security protocols (PGP, S/MIME)."},
            {"co": "CO5", "text": "Understand cyber laws, Indian IT Act, and forensics."}
        ],
        "units": [
            {"unit": 1, "title": "Advanced Cryptography", "hours": 9, "contents": "Threats, IDS, Blowfish, AES, ElGamal, Elliptic Curve Cryptography."},
            {"unit": 2, "title": "Public Key & Authentication", "hours": 9, "contents": "X.509, PKI hierarchy, Kerberos, Needham-Schroeder protocol."},
            {"unit": 3, "title": "Electronic Mail Security", "hours": 8, "contents": "PGP, S/MIME, RFC 5322, DKIM, email attack vectors."},
            {"unit": 4, "title": "Introduction to Cyber Security", "hours": 9, "contents": "Cybercrime classification, Indian and global legal perspectives, social engineering."},
            {"unit": 5, "title": "Cybercrime Tools & IT Act", "hours": 10, "contents": "Proxies, phishing, SQL injection, buffer overflows, Indian IT Act amendments."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Cryptography and Network Security: Principles and Practice, William Stallings."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNAIL314",
        "subject_name": "Reinforcement Learning",
        "category": "PEC3",
        "credits": 4,
        "objectives": ["Markov decision processes, dynamic programming, Q-learning, Deep RL."],
        "outcomes": [
            {"co": "CO1", "text": "Understand mathematics of reinforcement learning and multi-armed bandits."},
            {"co": "CO2", "text": "Formulate problems as Markov Decision Processes (MDP)."},
            {"co": "CO3", "text": "Solve Bellman equations using Policy Iteration and Value Iteration."},
            {"co": "CO4", "text": "Implement temporal difference learning, Q-learning, and SARSA."},
            {"co": "CO5", "text": "Build Deep Q-Networks (DQN) and policy gradient agents."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to RL", "hours": 8, "contents": "Bandit algorithms, exploration vs exploitation, value functions."},
            {"unit": 2, "title": "Markov Decision Processes", "hours": 10, "contents": "Markov property, Bellman expectation & optimality equations, policies."},
            {"unit": 3, "title": "Dynamic Programming", "hours": 8, "contents": "Policy evaluation, policy iteration, value iteration, contraction mapping."},
            {"unit": 4, "title": "Advanced Topics in RL", "hours": 8, "contents": "Deep Q-Networks (DQN), Policy Gradients, A3C, PPO, POMDPs."},
            {"unit": 5, "title": "Real-World Applications", "hours": 6, "contents": "Game playing, robotic control, OpenAI Gym environments, autonomous agents."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Reinforcement Learning: An Introduction, Richard S. Sutton & Andrew G. Barto."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNITL411",
        "subject_name": "Pattern Recognition and its Application",
        "category": "PEC3",
        "credits": 4,
        "objectives": ["Bayes decision theory, parameter estimation, dimensionality reduction, neural pattern classification."],
        "outcomes": [
            {"co": "CO1", "text": "Understand statistical decision theory and pattern recognition systems."},
            {"co": "CO2", "text": "Apply Bayes decision theory and minimum-error-rate classifiers."},
            {"co": "CO3", "text": "Estimate parameters using Maximum Likelihood and Bayesian estimation."},
            {"co": "CO4", "text": "Perform dimensionality reduction (PCA, Fisher LDA)."},
            {"co": "CO5", "text": "Classify patterns using neural networks and decision trees."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Pattern Recognition", "hours": 8, "contents": "Components of PR systems, statistical decision theory, learning paradigms."},
            {"unit": 2, "title": "Probability & Linear Algebra Recap", "hours": 15, "contents": "Joint probability, stationary processes, inner product, eigenvalues, SVD."},
            {"unit": 3, "title": "Bayes Decision Theory", "hours": 15, "contents": "Discriminant functions, normal density, ML estimation, clustering algorithms."},
            {"unit": 4, "title": "Dimensionality Reduction", "hours": 10, "contents": "PCA, Fisher discriminant analysis, factor analysis, linear classifiers."},
            {"unit": 5, "title": "Neural Networks & Non-Metric Methods", "hours": 10, "contents": "Feedforward neural nets, CNNs, CART decision trees."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Pattern Classification, R. O. Duda, P. E. Hart, D. G. Stork."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNCSLM320",
        "subject_name": "Applications of Cloud Computing",
        "category": "MDM4",
        "credits": 2,
        "objectives": ["Cloud service models (IaaS, PaaS, SaaS), virtualization, AWS/Azure architectures."],
        "outcomes": [
            {"co": "CO1", "text": "Describe key cloud computing concepts and service models."},
            {"co": "CO2", "text": "Differentiate between IaaS, PaaS, and SaaS deployments."},
            {"co": "CO3", "text": "Apply virtualization and hypervisors for server consolidation."},
            {"co": "CO4", "text": "Evaluate cloud platforms (AWS, Azure, GCP)."},
            {"co": "CO5", "text": "Design cost-optimized, secure, and resilient cloud architectures."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Cloud Computing", "hours": 5, "contents": "Cloud properties, service models, deployment models, networking."},
            {"unit": 2, "title": "Virtualization", "hours": 5, "contents": "Hypervisors, VM migration, high availability, disaster recovery."},
            {"unit": 3, "title": "Service Models (IaaS, PaaS, SaaS)", "hours": 5, "contents": "Resource virtualization (compute, storage, network), web services."},
            {"unit": 4, "title": "Cloud Programming & Environments", "hours": 5, "contents": "AWS, Azure, Google App Engine, cloud DevOps."},
            {"unit": 5, "title": "Cloud Security & Access", "hours": 5, "contents": "Authentication, authorization, audit logging, reliability and privacy."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Mastering Cloud Computing, Rajkumar Buyya, Christian Vecchiola."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNECLM304 / UNECP304",
        "subject_name": "Digital Signal Processing",
        "category": "MDM4",
        "credits": 4,
        "objectives": ["Z-transforms, DFT/FFT, FIR/IIR filter design, DSP processors."],
        "outcomes": [
            {"co": "CO1", "text": "Understand discrete-time signals and LTI systems."},
            {"co": "CO2", "text": "Apply Z-transforms to discrete-time analysis."},
            {"co": "CO3", "text": "Compute Discrete Fourier Transforms using FFT algorithms."},
            {"co": "CO4", "text": "Design digital Butterworth, Chebyshev, and FIR filters."},
            {"co": "CO5", "text": "Understand DSP processor hardware architectures."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Discrete Signals & Systems", "hours": 8, "contents": "Discrete signals, Z-transform, ROC, inverse Z-transform methods."},
            {"unit": 2, "title": "Transform Analysis of LTI Systems", "hours": 8, "contents": "DTFT, DFT properties, FFT algorithms (radix-2 DIT/DIF), circular convolution."},
            {"unit": 3, "title": "Digital Filter Structures", "hours": 8, "contents": "Direct form I/II, cascade, parallel structures for FIR and IIR filters."},
            {"unit": 4, "title": "Digital Filter Design", "hours": 8, "contents": "Bilinear transformation, impulse invariant, windowing methods (Hamming, Kaiser)."},
            {"unit": 5, "title": "DSP Processors & Applications", "hours": 8, "contents": "TMS320 family, pipelining, MAC unit, multirate DSP, audio processing."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Digital Signal Processing: Principles, Algorithms and Applications, Proakis & Manolakis."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNAIL307 / UNAIP307",
        "subject_name": "Introduction to Salesforce",
        "category": "VSEC4",
        "credits": 2,
        "objectives": ["Salesforce CRM, Force.com platform, data security model, Process Builder."],
        "outcomes": [
            {"co": "CO1", "text": "Understand Salesforce CRM and Sales Cloud standard objects."},
            {"co": "CO2", "text": "Create custom objects, fields, and validation rules."},
            {"co": "CO3", "text": "Configure page layouts and object relationships (Lookup, Master-Detail)."},
            {"co": "CO4", "text": "Manage security (profiles, permission sets, OWD, sharing rules)."},
            {"co": "CO5", "text": "Automate business workflows using Flow and Process Builder."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Sales Cloud", "hours": 3, "contents": "Leads, accounts, contacts, opportunities, multitenant architecture."},
            {"unit": 2, "title": "Custom Fields & Validation", "hours": 3, "contents": "Custom fields, formula fields, picklists, validation rules."},
            {"unit": 3, "title": "Page Layouts & Relationships", "hours": 3, "contents": "Master-detail, lookup, roll-up summary fields, search layouts."},
            {"unit": 4, "title": "Security Model in Salesforce", "hours": 3, "contents": "Field-level security, OWD, role hierarchy, sharing rules, manual sharing."},
            {"unit": 5, "title": "Automating Business Processes", "hours": 3, "contents": "Flows, Process Builder, approval processes, email alerts, queues."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Force.com Platform Fundamentals, Phil Choi, Chris McGuire."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNITL308 / UNITP308",
        "subject_name": "Information Coding Technique",
        "category": "VSEC4",
        "credits": 2,
        "objectives": ["Information theory, entropy, Huffman codes, cyclic codes, error correction."],
        "outcomes": [
            {"co": "CO10", "text": "Understand measure of information and entropy."},
            {"co": "CO11", "text": "Construct Huffman and Shannon-Fano source codes."},
            {"co": "CO12", "text": "Generate and decode cyclic block codes."},
            {"co": "CO13", "text": "Analyze error detection and syndrome decoding."},
            {"co": "CO14", "text": "Understand linear block codes and parity check matrices."}
        ],
        "units": [
            {"unit": 1, "title": "Information Theory", "hours": 3, "contents": "Entropy, mutual information, channel capacity, Shannon-Hartley theorem."},
            {"unit": 2, "title": "Coding Theory", "hours": 3, "contents": "Huffman coding, prefix codes, coding efficiency."},
            {"unit": 3, "title": "Cyclic Codes", "hours": 3, "contents": "Generator polynomials, generator & parity check matrices for cyclic codes."},
            {"unit": 4, "title": "Error Detection & Correction", "hours": 3, "contents": "Hamming distance, linear codes, forward error correction."},
            {"unit": 5, "title": "Linear Block Codes", "hours": 3, "contents": "Systematic linear block codes, syndrome decoding numericals."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Elements of Information Theory, Thomas M. Cover, Joy A. Thomas."}
        ]
    },
    {
        "semester": 6,
        "subject_code": "UNAIL308 / UNAIP308",
        "subject_name": "R Programming for Statistics and Data Science",
        "category": "VSEC4",
        "credits": 2,
        "objectives": ["R programming, dplyr data manipulation, ggplot2 graphics, hypothesis testing."],
        "outcomes": [
            {"co": "CO1", "text": "Master R syntax, data frames, matrices, and RStudio."},
            {"co": "CO2", "text": "Wrangle and clean datasets using dplyr and tidyr."},
            {"co": "CO3", "text": "Build statistical visualizations using ggplot2."},
            {"co": "CO4", "text": "Conduct t-tests, ANOVA, and linear regression in R."},
            {"co": "CO5", "text": "Implement basic ML models (classification and clustering)."}
        ],
        "units": [
            {"unit": 1, "title": "Fundamentals of R", "hours": 3, "contents": "R syntax, vectors, lists, data frames, importing/exporting CSVs."},
            {"unit": 2, "title": "Data Manipulation & Cleaning", "hours": 3, "contents": "dplyr filter, select, mutate, group_by, joins, handling missing data."},
            {"unit": 3, "title": "Data Visualization with ggplot2", "hours": 3, "contents": "Aesthetics, geoms, histograms, scatter plots, box plots, faceting."},
            {"unit": 4, "title": "Statistical Foundations in R", "hours": 3, "contents": "Descriptive statistics, normal/binomial distributions, t-tests, ANOVA."},
            {"unit": 5, "title": "Machine Learning in R", "hours": 3, "contents": "Train/test split, linear/logistic regression, k-means clustering."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "R for Data Science, Hadley Wickham & Garrett Grolemund."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNAIL306",
        "subject_name": "Data Networks",
        "category": "PCC11",
        "credits": 3,
        "objectives": ["OSI model, physical transmission, data link protocols, routing algorithms, transport layer."],
        "outcomes": [
            {"co": "CO1", "text": "Analyze OSI and TCP/IP layered networking architectures."},
            {"co": "CO2", "text": "Understand transmission media and physical signaling."},
            {"co": "CO3", "text": "Evaluate sliding window protocols, Ethernet (802.3), and Wi-Fi (802.11)."},
            {"co": "CO4", "text": "Solve routing algorithms (Dijkstra, Distance Vector, Link State, BGP)."},
            {"co": "CO5", "text": "Analyze TCP/UDP transport primitives and congestion control."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Computer Networks", "hours": 8, "contents": "LAN, MAN, WAN, OSI reference model, TCP/IP reference model."},
            {"unit": 2, "title": "Physical Layer", "hours": 8, "contents": "Fourier analysis, bandwidth, fiber optics, wireless transmission, multiplexing."},
            {"unit": 3, "title": "Data Link Layer", "hours": 8, "contents": "Framing, error control, sliding window protocols, CSMA/CD, Ethernet, Token Ring."},
            {"unit": 4, "title": "The Network Layer", "hours": 8, "contents": "Routing algorithms, shortest path, distance vector, link state, OSPF, BGP, IPv4/IPv6."},
            {"unit": 5, "title": "Transport & Application Layer", "hours": 8, "contents": "TCP, UDP, flow control, connection management, DNS, HTTP."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Computer Networks, Andrew S. Tanenbaum & David J. Wetherall."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNCSL303 / UNCSP303",
        "subject_name": "Design and Analysis of Algorithms",
        "category": "PCC13",
        "credits": 4,
        "objectives": ["Divide & conquer, greedy methods, dynamic programming, backtracking, NP-completeness."],
        "outcomes": [
            {"co": "CO1", "text": "Analyze asymptotic time complexities and recurrences."},
            {"co": "CO2", "text": "Apply greedy algorithms (Huffman coding, MST, fractional knapsack)."},
            {"co": "CO3", "text": "Design dynamic programming solutions (0/1 Knapsack, Floyd-Warshall)."},
            {"co": "CO4", "text": "Apply backtracking and branch-and-bound (N-Queens, TSP)."},
            {"co": "CO5", "text": "Classify P, NP, NP-Complete, and NP-Hard complexity classes."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction & Divide and Conquer", "hours": 7, "contents": "Time/space complexity, recurrence relations, Master theorem, Merge Sort, Quick Sort, Strassen's matrix mult."},
            {"unit": 2, "title": "Greedy Strategy", "hours": 7, "contents": "Optimal merge patterns, Huffman coding, Kruskal/Prim MST, Dijkstra's algorithm."},
            {"unit": 3, "title": "Dynamic Programming", "hours": 7, "contents": "0/1 Knapsack, Bellman-Ford, Floyd-Warshall all-pairs shortest path, matrix chain mult."},
            {"unit": 4, "title": "Backtracking & Branch and Bound", "hours": 7, "contents": "8-Queens, Hamiltonian cycle, Graph coloring, 15-puzzle, TSP branch-and-bound."},
            {"unit": 5, "title": "NP-Completeness", "hours": 7, "contents": "Deterministic vs non-deterministic algorithms, P, NP, NP-Complete reductions (3-SAT, Clique)."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Introduction to Algorithms (CLRS), Cormen, Leiserson, Rivest, Stein."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNCSL317",
        "subject_name": "Agile Scrum Master",
        "category": "PEC4",
        "credits": 4,
        "objectives": ["Scrum framework, sprint planning, backlog grooming, burndown charts, SAFe."],
        "outcomes": [
            {"co": "CO1", "text": "Identify core values and principles of Agile and Scrum."},
            {"co": "CO2", "text": "Differentiate empirical Scrum processes from traditional waterfall."},
            {"co": "CO3", "text": "Craft user stories and manage product backlogs."},
            {"co": "CO4", "text": "Analyze day-to-day responsibilities of a Scrum Master."},
            {"co": "CO5", "text": "Execute Sprint planning, reviews, and retrospectives."}
        ],
        "units": [
            {"unit": 1, "title": "Agile Principles & Scrum Overview", "hours": 9, "contents": "Agile Manifesto, Lean principles, empirical process control, iterative delivery."},
            {"unit": 2, "title": "Project Strategies & Backlog", "hours": 9, "contents": "Cross-functional teams, T-shaped skills, user stories, INVEST criteria, product backlog."},
            {"unit": 3, "title": "Project Organization & Estimation", "hours": 8, "contents": "Comparative estimation, Planning Poker, story slicing, Definition of Ready."},
            {"unit": 4, "title": "Sprint Planning & Execution", "hours": 9, "contents": "Sprint backlog, burndown charts, daily standups, sprint review, retrospective."},
            {"unit": 5, "title": "Scrum Roles & Scaled Agile", "hours": 10, "contents": "Product Owner, Scrum Master, team dynamics, SAFe framework overview."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "The Scrum Master Guidebook, Chandan Lal Patary."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNAIL441",
        "subject_name": "Applications of AI in Healthcare",
        "category": "PEC4",
        "credits": 4,
        "objectives": ["Medical image diagnostics, EHR processing, personalized genomics, healthcare ethics."],
        "outcomes": [
            {"co": "CO1", "text": "Understand foundational AI concepts in clinical healthcare."},
            {"co": "CO2", "text": "Apply deep learning to medical image analysis (MRI, CT, X-ray)."},
            {"co": "CO3", "text": "Utilize AI models for personalized treatment and drug response."},
            {"co": "CO4", "text": "Integrate AI with Electronic Health Records (EHR) and workflow."},
            {"co": "CO5", "text": "Assess ethical, privacy (HIPAA), and clinical regulatory standards."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to AI in Healthcare", "hours": 8, "contents": "Clinical opportunities, medical NLP, robotics in surgery, diagnostic accuracy."},
            {"unit": 2, "title": "AI in Medical Diagnostics", "hours": 8, "contents": "Radiology, MRI, CT segmentation, diabetic retinopathy detection, clinical validation."},
            {"unit": 3, "title": "Personalized Medicine & Genomics", "hours": 8, "contents": "Predicting drug efficacy, precision medicine, genomic biomarkers."},
            {"unit": 4, "title": "Healthcare Management & EHRs", "hours": 8, "contents": "Patient flow prediction, triage automation, EHR data standard (FHIR, HL7)."},
            {"unit": 5, "title": "Ethics, Regulation & HIPAA", "hours": 8, "contents": "Patient privacy, algorithmic bias in medical triage, FDA AI clearances."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Machine Learning and AI for Healthcare, Arjun Panesar."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNITL413",
        "subject_name": "AWS Cloud Computing Services",
        "category": "PEC4",
        "credits": 4,
        "objectives": ["AWS architecture, EC2 compute, S3 storage, VPC networking, RDS databases."],
        "outcomes": [
            {"co": "CO1", "text": "Understand AWS global infrastructure and cloud architecture."},
            {"co": "CO2", "text": "Configure S3 buckets, storage classes, and lifecycle policies."},
            {"co": "CO3", "text": "Deploy and scale EC2 virtual instances with load balancers."},
            {"co": "CO4", "text": "Design secure VPCs, subnets, route tables, and gateways."},
            {"co": "CO5", "text": "Implement security groups, NACLs, IAM roles, and RDS databases."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction to Cloud Computing", "hours": 8, "contents": "Cloud models (IaaS/PaaS/SaaS), deployment types, AWS global regions and AZs."},
            {"unit": 2, "title": "AWS IAM & Storage Services", "hours": 8, "contents": "IAM users, roles, policies, S3 buckets, storage tiers, cross-region replication."},
            {"unit": 3, "title": "AWS EC2 Service", "hours": 8, "contents": "Instance types, pricing, AMIs, EBS volumes, Auto Scaling, Elastic Load Balancers."},
            {"unit": 4, "title": "AWS VPC Part I", "hours": 8, "contents": "VPC architecture, CIDR blocks, public/private subnets, Internet Gateways, NAT Gateways."},
            {"unit": 5, "title": "AWS VPC Part II & RDS", "hours": 8, "contents": "Security Groups vs NACLs, Amazon RDS, DynamoDB, CloudFormation, AWS CLI."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Cloud Computing Principles and Paradigms, Rajkumar Buyya, Wiley."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNAIL316",
        "subject_name": "Computer Vision",
        "category": "PEC4",
        "credits": 4,
        "objectives": ["Image filtering, feature descriptors, camera geometry, object recognition, Vision Transformers."],
        "outcomes": [
            {"co": "CO1", "text": "Understand image representation, spatial filtering, and convolutions."},
            {"co": "CO2", "text": "Extract visual features using SIFT, SURF, and HOG."},
            {"co": "CO3", "text": "Model camera geometry, intrinsic/extrinsic calibration parameters."},
            {"co": "CO4", "text": "Implement optical flow, motion tracking, and Kalman filtering."},
            {"co": "CO5", "text": "Apply modern object detectors (YOLO) and Vision Transformers (ViT)."}
        ],
        "units": [
            {"unit": 1, "title": "Introduction & Image Formation", "hours": 8, "contents": "Image sampling, quantization, color spaces, spatial filtering, Fourier domain."},
            {"unit": 2, "title": "Visual Features & Segmentation", "hours": 9, "contents": "Edge detection (Canny), SIFT, SURF, HOG, watershed, graph cut segmentation."},
            {"unit": 3, "title": "Geometric Techniques & Calibration", "hours": 8, "contents": "Pinhole camera, intrinsic/extrinsic parameters, epipolar geometry, stereo vision."},
            {"unit": 4, "title": "Motion Analysis & Tracking", "hours": 9, "contents": "Optical flow (Lucas-Kanade), motion field, Kalman filter tracking, particle filters."},
            {"unit": 5, "title": "Object Recognition & Vision Transformers", "hours": 8, "contents": "CNN detectors, R-CNN, YOLO, Vision Transformers (ViT, Swin Transformer)."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Computer Vision: Algorithms and Applications, Richard Szeliski."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNDIL428",
        "subject_name": "Data Science and its Applications",
        "category": "PEC4",
        "credits": 4,
        "objectives": ["Mathematical foundations for data science, multivariate regression, LDA, QDA."],
        "outcomes": [
            {"co": "CO1", "text": "Understand linear algebra and vector space foundations for data science."},
            {"co": "CO2", "text": "Analyze multivariate probability distributions and hypothesis testing."},
            {"co": "CO3", "text": "Formulate regression frameworks (Ridge, LASSO, Elastic Net)."},
            {"co": "CO4", "text": "Evaluate statistical model fit using AIC, BIC, and Cook's distance."},
            {"co": "CO5", "text": "Apply Linear and Quadratic Discriminant Analysis for classification."}
        ],
        "units": [
            {"unit": 1, "title": "Linear Algebra for Data Science", "hours": 12, "contents": "Vector geometry, matrix projections, null space, pseudo-inverse, eigenvalues."},
            {"unit": 2, "title": "Descriptive & Multivariate Statistics", "hours": 12, "contents": "Covariance matrices, multivariate normal distributions, hypothesis testing."},
            {"unit": 3, "title": "Typology of Data Science", "hours": 12, "contents": "Optimization problems, multivariate linear regression, variable subset selection."},
            {"unit": 4, "title": "Advanced Regression Models", "hours": 12, "contents": "Gauss-Markov theorem, Ridge, LASSO, Elastic Net, Gaussian Process regression, AIC/BIC."},
            {"unit": 5, "title": "Classification Topologies", "hours": 10, "contents": "Linear Discriminant Analysis (LDA), QDA, logistic regression, CART, CHAID."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Applied Statistics and Probability for Engineers, Douglas Montgomery."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNDIL430 / UNDIL423",
        "subject_name": "Cyber Security and Privacy",
        "category": "PEC5",
        "credits": 4,
        "objectives": ["GRC frameworks, network defenses, cryptography, privacy regulations (DPDP, GDPR)."],
        "outcomes": [
            {"co": "CO1", "text": "Explain cyber security basics, attack surfaces, and CIA triad."},
            {"co": "CO2", "text": "Apply NIST GRC frameworks and security policies (ISSP, SYSSP)."},
            {"co": "CO3", "text": "Implement cryptographic access control models (DAC, MAC, RBAC)."},
            {"co": "CO4", "text": "Assess organizational risks and social media attack vectors."},
            {"co": "CO5", "text": "Understand privacy attacks, browser fingerprinting, and GDPR/DPDP laws."}
        ],
        "units": [
            {"unit": 1, "title": "Fundamentals of Cyber Security", "hours": 12, "contents": "Attack types (malware, phishing, spoofing), CIA triad, internet governance (ICANN)."},
            {"unit": 2, "title": "Governance, Risk & Compliance (GRC)", "hours": 12, "contents": "NIST framework, security policies (ESSP, ISSP), risk mitigation strategies."},
            {"unit": 3, "title": "Defense Mechanisms & Technologies", "hours": 12, "contents": "Symmetric/asymmetric crypto, 2FA, biometrics, firewalls, IDS/IPS, Cyber Kill Chain."},
            {"unit": 4, "title": "Organizational Security & Society", "hours": 12, "contents": "Insider threats, ransomware economic impact, IPR, social computing risks."},
            {"unit": 5, "title": "Privacy & Data Protection Regulations", "hours": 12, "contents": "Anonymity, pseudonyms, browser fingerprinting, India DPDP Act, GDPR."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Information Security: Principles and Practice, S. Kumar, Wiley."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNDIL429",
        "subject_name": "Augmented Reality Virtual Reality (ARVR)",
        "category": "PEC4",
        "credits": 4,
        "objectives": ["AR/VR hardware, spatial tracking, Unity game engine AR integration, HMDs."],
        "outcomes": [
            {"co": "CO1", "text": "Understand basic concepts, optics, and applications of AR."},
            {"co": "CO2", "text": "Analyze spatial display models and tracking technologies."},
            {"co": "CO3", "text": "Build interactive AR applications using Unity game engine."},
            {"co": "CO4", "text": "Understand head-mounted displays and virtual reality psychology."},
            {"co": "CO5", "text": "Design immersive 3D user interactions and virtual environments."}
        ],
        "units": [
            {"unit": 1, "title": "Basics of Augmented Reality", "hours": 12, "contents": "AR architecture, tracking, display types, mobile AR frameworks (ARCore, ARKit)."},
            {"unit": 2, "title": "AR Hardware & Sensors", "hours": 12, "contents": "Spatial displays, haptics, visual perception, IMU tracking, optical SLAM."},
            {"unit": 3, "title": "AR Development in Unity", "hours": 12, "contents": "Game loops, rigidbodies, colliders, raycasting, physics scripting in C#."},
            {"unit": 4, "title": "Introduction to Virtual Reality", "hours": 12, "contents": "HMDs (Oculus, HTC Vive), field of view, latency, motion sickness mitigation."},
            {"unit": 5, "title": "VR Interaction Systems", "hours": 12, "contents": "Human-centered VR design, 3D input devices, teleportation, spatial audio."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "The VR Book: Human-Centered Design for Virtual Reality, Jason Jerald."}
        ]
    },
    {
        "semester": 7,
        "subject_code": "UNECLM313",
        "subject_name": "Digital Image Processing and its Applications",
        "category": "MDM5",
        "credits": 4,
        "objectives": ["2D image processing, spatial/frequency filtering, morphological operations, compression."],
        "outcomes": [
            {"co": "CO1", "text": "Understand image sampling, quantization, and spatial enhancement."},
            {"co": "CO2", "text": "Perform frequency domain filtering and image restoration."},
            {"co": "CO3", "text": "Apply edge detection and morphological operations (erosion, dilation)."},
            {"co": "CO4", "text": "Evaluate color spaces and compression standards (JPEG, LZW)."},
            {"co": "CO5", "text": "Apply 2D wavelets and pattern recognition using CNNs."}
        ],
        "units": [
            {"unit": 1, "title": "Digital Image Fundamentals", "hours": 9, "contents": "Human visual perception, image sampling, quantization, histogram equalization, spatial filters."},
            {"unit": 2, "title": "Filtering in Frequency Domain", "hours": 9, "contents": "2D DFT, homomorphic filtering, noise models, Wiener inverse filtering."},
            {"unit": 3, "title": "Segmentation & Morphology", "hours": 9, "contents": "Canny edge detector, Hough transform, erosion, dilation, opening, closing."},
            {"unit": 4, "title": "Color & Image Compression", "hours": 7, "contents": "RGB, HSI models, Huffman coding, arithmetic coding, JPEG standard."},
            {"unit": 5, "title": "Image Transforms & Recognition", "hours": 6, "contents": "DCT, Wavelets, decision-theoretic classification, CNN image features."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Digital Image Processing, Rafael C. Gonzalez & Richard E. Woods."}
        ]
    },
    {
        "semester": 8,
        "subject_code": "UNISP401",
        "subject_name": "Research Methodology",
        "category": "RM",
        "credits": 4,
        "objectives": ["Scientific research process, hypothesis testing, academic writing, ethics and IPR."],
        "outcomes": [
            {"co": "CO1", "text": "Define scientific research problems and experimental designs."},
            {"co": "CO2", "text": "Formulate research hypotheses using inductive/deductive reasoning."},
            {"co": "CO3", "text": "Select sampling methods and data collection instruments."},
            {"co": "CO4", "text": "Perform parametric and non-parametric hypothesis tests (ANOVA, Chi-square)."}
        ],
        "units": [
            {"unit": 1, "title": "Science and Research Foundations", "hours": 7, "contents": "Scientific inquiry, research types, problem formulation, research objectives."},
            {"unit": 2, "title": "Research Design & Literature Review", "hours": 8, "contents": "Exploratory, descriptive designs, literature synthesis, indexing databases."},
            {"unit": 3, "title": "Measurement and Data Collection", "hours": 8, "contents": "Primary/secondary sources, survey design, measurement scales (nominal, ordinal, interval, ratio)."},
            {"unit": 4, "title": "Statistical Hypothesis Testing", "hours": 7, "contents": "Z-test, t-test, F-test, ANOVA, Chi-square, non-parametric tests (Kruskal-Wallis)."}
        ],
        "references": [
            {"type": "TEXTBOOK", "details": "Research Methodology: Methods and Techniques, C. R. Kothari."}
        ]
    }
]
