"""Original college-level quiz packs for broad academic preparation."""


def _question(prompt, options, answer_index, explanation):
    return {
        "prompt": prompt,
        "options": dict(zip("abcd", options)),
        "correct_option": "abcd"[answer_index],
        "explanation": explanation,
    }


def _fact_pack(title, subject, description, minutes, fact_text):
    facts = []
    for line in fact_text.strip().splitlines()[:25]:
        prompt, answer = (part.strip() for part in line.split("|", 1))
        facts.append((prompt, answer))

    answers = [answer for _, answer in facts]
    questions = []
    for index, (prompt, answer) in enumerate(facts):
        distractors = []
        offset = 1
        while len(distractors) < 3:
            candidate = answers[(index + offset) % len(answers)]
            if candidate != answer and candidate not in distractors:
                distractors.append(candidate)
            offset += 1
        correct_slot = index % 4
        options = distractors.copy()
        options.insert(correct_slot, answer)
        questions.append(
            _question(
                prompt,
                options,
                correct_slot,
                "{} is the correct answer for this question.".format(answer),
            )
        )
    return {
        "title": title,
        "subject": subject,
        "description": description,
        "duration_minutes": minutes,
        "questions": questions,
    }


COLLEGE_QUIZ_PACKS = [
    _fact_pack("Python Fundamentals", "Computer Science & Digital Literacy", "Core Python syntax, data types, control flow, functions, and file handling.", 35, """
What immutable sequence is commonly used to store ordered values in Python?|tuple
What keyword begins a Python function definition?|def
What value does bool(0) return?|False
Which operator performs integer division in Python?|//
Which operator raises a number to a power?|**
Which built-in function reads input as a string?|input
Which built-in returns the number of items in a container?|len
Which keyword imports a module?|import
Which method adds one item to the end of a Python list?|append
Which symbol starts a Python comment?|#
What data type represents text in Python?|str
What exception is raised for a missing dictionary key when using bracket access?|KeyError
What keyword handles an exception block?|except
Which construct executes indented code repeatedly over an iterable?|for loop
What keyword skips the rest of the current loop iteration?|continue
Which keyword returns a value from a function?|return
What value represents no object in Python?|None
Which method removes and returns the final item of a list?|pop
What built-in creates an independent view of dictionary keys?|keys
Which construct groups reusable code into a named block?|function
What parameter style allows a variable number of positional arguments?|*args
What parameter style allows a variable number of keyword arguments?|**kwargs
Which standard file mode opens a text file for writing?|w
What keyword creates a local variable inside a function?|global
Which Python construct creates a new list by transforming or filtering an iterable?|list comprehension
"""),
    _fact_pack("Computer Networks", "Computer Science & Digital Literacy", "A foundation assessment of networking models, protocols, addressing, and security.", 35, """
Which protocol translates a domain name to an IP address?|DNS
Which protocol transfers web pages over a connection?|HTTP
Which secure protocol protects web traffic with encryption?|HTTPS
Which protocol sends application messages in a connectionless unreliable mode?|UDP
Which protocol provides reliable ordered byte-stream delivery?|TCP
Which device forwards packets between IP networks?|router
Which device primarily forwards Ethernet frames within a LAN?|switch
What address identifies a network interface at the link layer?|MAC address
What address identifies a network interface at the internet layer?|IP address
Which protocol maps an IPv4 address to a MAC address on a local network?|ARP
What address commonly identifies the outgoing point for devices on a subnet?|default gateway
What 32-bit IPv4 range has the prefix 192.168.1.0/24?|192.168.1.0 to 192.168.1.255
Which network layer is responsible for end-to-end port addressing in the TCP/IP model?|transport
Which transport protocol uses a three-way handshake?|TCP
Which application protocol retrieves email from a server?|IMAP
Which protocol securely copies files or commands over a network?|SSH
What port does HTTPS commonly use?|443
What port does DNS commonly use over UDP and TCP?|53
What topology connects every host to a common central switch?|star
What device restricts traffic according to rules?|firewall
What form of network divides broadcast domains at Layer 3?|subnet
What type of attack impersonates a trusted service to capture users' information?|phishing
What does VPN stand for?|Virtual Private Network
Which TCP/IP model layer maps most directly to the OSI network layer?|internet
What mechanism dynamically assigns IP configuration to hosts?|DHCP
"""),
    _fact_pack("Databases and SQL", "Computer Science & Digital Literacy", "Relational models, SQL, keys, joins, transactions, and normalization.", 35, """
What SQL keyword retrieves rows from a table?|SELECT
What SQL keyword filters rows by a condition?|WHERE
What SQL keyword combines rows from tables by a related column?|JOIN
Which join returns matching rows plus unmatched rows from the left table?|LEFT JOIN
Which SQL clause sorts the result set?|ORDER BY
Which SQL clause groups rows sharing a value?|GROUP BY
Which aggregate function counts rows or non-null values?|COUNT
Which aggregate function returns a column's average?|AVG
What constraint uniquely identifies each row in a table?|primary key
What constraint links a table to a primary key in another table?|foreign key
What property prevents a column from accepting NULL values?|NOT NULL
Which normal form removes repeating groups in a first-table design?|first normal form
Which normal form removes partial dependency on a composite key?|second normal form
Which normal form removes transitive dependencies on non-key attributes?|third normal form
What transaction property ensures all operations commit or roll back together?|atomicity
What transaction property ensures committed changes survive failures?|durability
What property limits concurrent transactions from observing inconsistent intermediate states?|isolation
What property guarantees a transaction leaves the database valid after completion?|consistency
What SQL statement changes existing rows?|UPDATE
What SQL statement adds new rows?|INSERT
What SQL statement removes rows?|DELETE
What structure improves lookup speed at the cost of storage and update work?|index
What database object is a saved parameterized SQL query?|view
What design stores one logical fact without unrelated redundancy?|normalization
What clause limits the number of rows returned by some SQL implementations?|LIMIT
"""),
    _fact_pack("Operating Systems", "Computer Science & Digital Literacy", "Processes, memory, file systems, concurrency, and scheduling fundamentals.", 35, """
What resource abstraction represents a running program instance?|process
What execution unit shares a process address space with siblings?|thread
What mechanism gives processes isolated virtual address spaces?|virtual memory
What fixed-size memory block is used by paging?|page
What mechanism maps virtual addresses to physical addresses?|page table
Which CPU state prevents a process from issuing blocking operations directly?|user mode
Which scheduler criterion minimizes average waiting time for a given run order?|shortest remaining time
What scheduling object holds processes waiting for CPU time?|ready queue
What deadlock condition lets a process keep resources while waiting for others?|hold and wait
What deadlock strategy is resource prevention, avoidance, detection, or recovery?|avoidance
What synchronization primitive allows only one thread into a critical section?|mutex
What primitive lets threads wait for and signal an integer-based condition?|semaphore
What shared-data region may not be accessed by multiple threads concurrently?|critical section
What problem occurs when process results depend on nondeterministic interleaving?|race condition
What page replacement policy evicts the page unused for the longest time?|least recently used
What disk abstraction maps logical files to allocated blocks?|file system
Which allocation unit is the basic addressable block in a typical file system?|inode
What system call pattern creates a child process in Unix-like systems?|fork
What system call replaces a process image with a new program in Unix-like systems?|exec
What kernel mechanism handles CPU, device, and software events?|interrupt
What memory area stores dynamically allocated heap objects?|heap
What memory area stores function call frames and local variables?|stack
What technique writes dirty cache or buffer data to persistent storage?|write-back
Which operating-system model places applications in separate user-space processes?|microkernel
What mechanism redirects a process's standard output to a file or pipe?|redirection
"""),
    _fact_pack("Digital Security and Privacy", "Computer Science & Digital Literacy", "Foundational security goals, attacks, authentication, and safe digital practices.", 35, """
What security goal prevents unauthorized disclosure of information?|confidentiality
What security goal prevents unauthorized modification of information?|integrity
What security goal ensures a resource is usable when needed?|availability
What attack tries many passwords or keys until one succeeds?|brute force
What attack uses a known-bad site to collect credentials from a trusted-looking page?|phishing
What type of malicious software secretly replicates without user consent?|virus
What software category encrypts files and demands payment for recovery?|ransomware
What attack overwhelms a service with traffic or requests?|denial of service
What authentication factor relies on a user's physical traits?|biometric
What authentication factor is something the user knows?|password
What control asks for a second independent proof after the password?|multifactor authentication
What cryptographic primitive converts data irreversibly to a fixed digest?|hash
What process makes content unreadable without a key?|encryption
What process restores ciphertext using a key?|decryption
Which key is shared privately by a sender and recipient in symmetric encryption?|secret key
Which key in an asymmetric pair may be publicly distributed?|public key
What document associates an identity with a public key?|digital certificate
What protocol validates and authenticates a website connection?|TLS
What control records suspected security events for investigation?|logging
What principle grants only permissions needed for a task?|least privilege
What defense isolates a system or network segment into a restricted zone?|segmentation
What attack injects SQL text through an application input?|SQL injection
What attack runs a victim's browser script through a vulnerable page?|cross-site scripting
What backup strategy restores from copies made after an earlier baseline?|incremental backup
What password practice stores unique, unpredictable credentials per service?|password reuse avoidance
"""),
    _fact_pack("College Algebra and Functions", "Mathematics & Statistics", "Algebraic manipulation, equations, functions, sequences, and inequalities.", 40, """
What is 3x + 5 when x = 4?|17
Solve x + 7 = 12.|x = 5
Solve 2x = 18.|x = 9
Solve 3x - 6 = 9.|x = 5
What is the slope of y = 4x - 7?|4
What is the y-intercept of y = 4x - 7?|-7
What is the degree of 5x^3 - 2x + 1?|3
What is (x + 3)(x - 3)?|x^2 - 9
Factor x^2 - 25.|(x - 5)(x + 5)
What are the roots of (x - 2)(x + 1) = 0?|x = 2 and x = -1
What is the quadratic formula?|x = (-b ± sqrt(b^2 - 4ac))/(2a)
What is the discriminant of ax^2 + bx + c?|b^2 - 4ac
A discriminant of zero means how many real roots?|one repeated real root
What is the value of f(3) if f(x) = x^2 + 1?|10
What is the domain of f(x) = 1/x?|all real x except 0
What test determines whether a graph is a function of x?|vertical line test
What transformation maps f(x) to f(x - h)?|a horizontal shift
What is the inverse operation of exponentiation by a positive base?|logarithm
What is log10(1000)?|3
What is e^0?|1
What is ln(e^5)?|5
Solve |x| = 4.|x = 4 or x = -4
What is the next term after 5, 10, 20, 40?|80
What sequence has a constant difference between terms?|arithmetic sequence
What sequence has a constant ratio between terms?|geometric sequence
"""),
    _fact_pack("Calculus Essentials", "Mathematics & Statistics", "Limits, derivatives, integrals, and basic applications in one variable.", 40, """
What limit describes instantaneous change of a function?|derivative
What limit describes net signed accumulation of a function?|definite integral
What is the derivative of x^n?|nx^(n-1)
What rule differentiates f(x)g(x)?|product rule
What rule differentiates f(g(x))?|chain rule
What is the derivative of sin x?|cos x
What is the derivative of cos x?|-sin x
What is the derivative of e^x?|e^x
What is the derivative of ln x?|1/x
What derivative sign indicates a local maximum candidate?|change from positive to negative
What derivative sign indicates a function is increasing?|positive
What derivative sign indicates a function is decreasing?|negative
What is the integral of x^n for n != -1?|x^(n+1)/(n+1) + C
What is the integral of 1/x?|ln|x| + C
What is the integral of cos x?|sin x + C
What theorem connects differentiation and integration?|Fundamental Theorem of Calculus
What limit is used for an instantaneous velocity calculation?|derivative of position
What derivative gives acceleration when position is known?|second derivative
What integral gives displacement from velocity on [a,b]?|definite integral of velocity
What point has f'(c) = 0 or is undefined?|critical point
What theorem guarantees a derivative of zero at an interior extremum?|Fermat's theorem
What test uses f''(x) for concavity?|second derivative test
What is an antiderivative?|a function whose derivative is the integrand
What is a Riemann sum?|a finite sum approximating area
What improper integral has an infinite limit or integrand discontinuity?|improper integral
"""),
    _fact_pack("Probability and Statistics", "Mathematics & Statistics", "Descriptive statistics, probability laws, distributions, sampling, and inference.", 40, """
What measure is the arithmetic average of observations?|mean
What measure is the middle ordered observation?|median
What measure is the most frequent observation?|mode
What statistic measures the spread of values around the mean?|variance
What statistic is the square root of variance?|standard deviation
What probability range must every event satisfy?|between 0 and 1
What events cannot happen at the same time?|mutually exclusive events
What rule adds probabilities for mutually exclusive events?|addition rule
What rule combines probability with the chance of another event given it?|conditional probability
What is P(A and B) for independent events?|P(A) times P(B)
What is P(A|B) in terms of joint and marginal probability?|P(A and B)/P(B)
What distribution describes counts of successes in n independent Bernoulli trials?|binomial
What parameter pair describes a normal distribution?|mean and standard deviation
What distribution has equal probability at every point in a continuous interval?|uniform
What theorem describes the distribution of a large-sample mean?|central limit theorem
What estimate is a single value for a population parameter?|point estimate
What estimate gives a range of plausible parameter values?|confidence interval
What test statistic is used for a mean when population variance is known?|z statistic
What test statistic is used for a mean when population variance is unknown?|t statistic
What null and alternative form begins a hypothesis test?|hypotheses
What error rejects a true null hypothesis?|Type I error
What error fails to reject a false null hypothesis?|Type II error
What quantity is the probability of observing the sample or more extreme under H0?|p-value
What graph summarizes a five-number summary?|box plot
What bias occurs when the sample differs systematically from the population?|sampling bias
"""),
    _fact_pack("Discrete Mathematics", "Mathematics & Statistics", "Logic, sets, combinatorics, graphs, and proof techniques.", 40, """
What connective means both propositions are true?|and
What connective means at least one proposition is true?|or
What connective reverses the truth value of a proposition?|not
What connective is false only when the antecedent is true and consequent is false?|implication
What proposition is true for every truth-value assignment?|tautology
What proposition is false for every truth-value assignment?|contradiction
What rule infers Q from P and P implies Q?|modus ponens
What rule infers not P from P implies Q and not Q?|modus tollens
What set contains no elements?|empty set
What set operation contains elements in both sets?|intersection
What set operation contains elements in at least one of two sets?|union
What set operation contains elements in A but not B?|set difference
What formula gives n choose k?|n!/(k!(n-k)!)
What counting principle multiplies independent choices?|multiplication principle
What graph property is the number of incident edges at a vertex?|degree
What graph has a path that uses every edge exactly once?|Eulerian graph
What graph has a path that visits every vertex exactly once?|Hamiltonian graph
What graph has no cycles?|tree
What proof assumes the negation to derive a contradiction?|proof by contradiction
What proof proves P(n+1) after proving P(n)?|mathematical induction
What relation is reflexive, symmetric, and transitive?|equivalence relation
What function maps distinct inputs to distinct outputs?|injective function
What function has every codomain element mapped to by at least one input?|surjective function
What function is both injective and surjective?|bijective function
What recurrence defines Fibonacci numbers for n at least 2?|F(n)=F(n-1)+F(n-2)
"""),
    _fact_pack("Principles of Accounting", "Business & Economics", "Accounting equations, statements, cycles, and internal controls.", 35, """
What accounting equation relates assets, liabilities, and equity?|Assets = Liabilities + Equity
What account type increases with credits under normal accounting rules?|revenue
What account type increases with debits?|asset
What account records amounts owed to suppliers?|accounts payable
What account records amounts customers owe the firm?|accounts receivable
What financial statement reports assets and claims on a specific date?|balance sheet
What statement reports revenues and expenses over a period?|income statement
What statement explains cash changes across operating, investing, and financing?|cash flow statement
What principle matches expenses with related revenues?|matching principle
What principle recognizes revenue when earned and measurable?|revenue recognition
What basis records transactions when cash changes hands?|cash basis
What basis records revenue and expense when incurred rather than when cash moves?|accrual basis
What journal entry records a transaction using debit and credit?|double-entry
What normal balance is associated with expense accounts?|debit
What worksheet step removes temporary balances at period end?|closing
What account reduces the recorded value of an asset?|contra asset
What contra account offsets inventory revenue for customer returns?|sales returns and allowances
What method adjusts a separate estimate for doubtful accounts?|allowance method
What inventory method assumes first units purchased are sold first?|FIFO
What inventory method assumes latest units purchased are sold first?|LIFO
What cost is spread over a plant asset's useful life?|depreciation
What costing record assigns direct material and labor to a custom job?|job order costing
What system maintains perpetual inventory quantity records?|perpetual inventory
What control separates custody of assets from their recordkeeping?|segregation of duties
What ratio divides current assets by current liabilities?|current ratio
"""),
    _fact_pack("Microeconomics", "Business & Economics", "Supply, demand, elasticities, costs, competition, and market failures.", 35, """
What curve shows desired purchases at alternative prices?|demand
What curve shows offered quantity at alternative prices?|supply
Where quantity demanded equals quantity supplied?|equilibrium
What movement occurs when own-price changes along a curve?|change in quantity
What shift happens when income or tastes change at every price?|change in demand
What demand measure is percentage change in quantity divided by percentage change in price?|price elasticity of demand
Demand is elastic when elasticity magnitude exceeds what?|1
What cost changes with production quantity?|variable cost
What cost remains unchanged across a relevant production range?|fixed cost
What cost has not been recovered and should not affect future decisions?|sunk cost
What cost is the value of the best forgone alternative?|opportunity cost
What market structure has many firms selling identical products?|perfect competition
What market structure has one seller with market power?|monopoly
What market structure has a few interdependent firms?|oligopoly
What market structure has differentiated products and easy entry?|monopolistic competition
What cost to society arises beyond private production costs?|negative externality
What good is nonrival and nonexcludable?|public good
What good is rival and excludable?|private good
What principle holds when all mutually beneficial trades are exhausted?|Pareto efficiency
What consumer objective is measured by utility?|satisfaction
What rate compares marginal utility per dollar across goods?|equimarginal condition
What market power condition sets marginal revenue equal to marginal cost?|profit-maximizing output
What tax or subsidy can correct a market externality?|Pigouvian tax or subsidy
What measure gives additional revenue from one more unit?|marginal revenue
What measure gives additional cost from one more unit?|marginal cost
"""),
    _fact_pack("Macroeconomics", "Business & Economics", "GDP, inflation, unemployment, fiscal policy, monetary policy, and growth.", 35, """
What measure values final goods and services produced domestically over a period?|GDP
What GDP measure uses constant prices?|real GDP
What GDP measure uses current prices?|nominal GDP
What index summarizes changes in a market basket of consumer goods?|consumer price index
What inflation-adjusted value is called for wages or interest?|real value
What index measures inflation of prices paid by producers at stages of production?|producer price index
What labor category has no job but is actively seeking work?|unemployed
What labor category includes employed and unemployed people?|labor force
What unemployment occurs when workers switch jobs or enter the labor force?|frictional
What unemployment follows a mismatch between skills and available jobs?|structural
What unemployment rises during economic downturns?|cyclical
What policy changes government spending or taxes?|fiscal policy
What policy changes interest rates or the money supply?|monetary policy
What central-bank target influences short-term market rates?|policy interest rate
What open-market action increases bank reserves by central-bank purchases?|expansionary monetary policy
What tax relationship is G - T for a government budget?|budget deficit
What account records exports, imports, income, and transfers across borders?|balance of payments
What exchange arrangement fixes a currency's value to another currency?|fixed exchange rate
What exchange arrangement is set mainly by supply and demand?|floating exchange rate
What increase in real GDP per person measures over time?|economic growth
What factor raises worker output through better skills and knowledge?|human capital
What factor raises growth through new machinery and infrastructure?|physical capital
What factor reduces growth by using machines and infrastructure without replacement?|depreciation
What model explains growth through saving, capital, and diminishing returns?|Solow growth model
What measure shows average growth accounting for proportional compounding?|geometric mean
"""),
    _fact_pack("Corporate Finance", "Business & Economics", "Time value, risk, valuation, capital structure, and working capital.", 35, """
What value today is the present value of future cash flows?|discounted value
What rate discounts future cash flows?|discount rate
What rule accepts a project with positive net present value?|NPV rule
What discount rate makes a project's net present value zero?|internal rate of return
What ratio measures revenue relative to average assets?|asset turnover
What ratio measures net income relative to sales?|profit margin
What formula combines profit margin, asset turnover, and leverage?|DuPont identity
What cost is a weighted average of debt and equity financing?|WACC
What market risk measure is represented by beta?|systematic risk
What unsystematic risk can be reduced by diversification?|firm-specific risk
What model prices required return as risk-free rate plus beta times market premium?|CAPM
What instrument is a claim to residual ownership of a company?|common stock
What instrument promises fixed interest and principal repayment?|bond
What dividend distribution is a cash payment to shareholders?|cash dividend
What repurchase reduces shares outstanding and may raise earnings per share?|share buyback
What ratio compares debt to equity financing?|debt-to-equity ratio
What metric is operating cash flow minus required reinvestment?|free cash flow
What principle states that financing mix may not matter in perfect markets?|Modigliani-Miller proposition
What risk is that a firm cannot meet short-term obligations?|liquidity risk
What risk is that interest costs rise after a variable-rate loan resets?|interest-rate risk
What risk is that exchange rates change foreign-currency cash flows?|currency risk
What working-capital measure is current assets minus current liabilities?|net working capital
What inventory period measures the time inventory remains unsold?|days inventory outstanding
What credit term provides the cash discount for paying by the first date?|invoice discount
What valuation method discounts a firm's future cash flows?|discounted cash flow
"""),
    _fact_pack("Cell Biology", "Life Sciences", "Cell structures, membranes, metabolism, division, and signaling.", 35, """
What organelle contains most of a eukaryotic cell's DNA?|nucleus
What organelle synthesizes ATP through aerobic respiration?|mitochondrion
What organelle performs photosynthesis in plants and algae?|chloroplast
What molecular machines synthesize proteins from mRNA?|ribosomes
What membrane network synthesizes and processes proteins and lipids?|endoplasmic reticulum
What organelle modifies, sorts, and packages proteins and lipids?|Golgi apparatus
What vesicle contains enzymes for intracellular digestion?|lysosome
What membrane separates a cell from its environment?|plasma membrane
What model describes the fluid, mosaic structure of membranes?|fluid mosaic model
What passive movement spreads molecules from high to low concentration?|diffusion
What diffusion of water across a semipermeable membrane is called?|osmosis
What transport moves substances against a gradient using energy?|active transport
What cellular process imports materials into vesicles?|endocytosis
What cellular process exports vesicle contents outside the cell?|exocytosis
What phase copies DNA before cell division?|S phase
What process divides a nucleus into two identical nuclei?|mitosis
What process divides the cytoplasm after nuclear division?|cytokinesis
What process reduces chromosome number for gamete formation?|meiosis
What pair of chromosomes carries the same genes in corresponding positions?|homologous chromosomes
What macromolecule carries genetic information?|DNA
What RNA molecule carries codons from DNA to ribosomes?|mRNA
What RNA molecule delivers amino acids during translation?|tRNA
What enzyme unwinds DNA at a replication fork?|helicase
What enzyme synthesizes new DNA strands?|DNA polymerase
What signaling molecule binds a specific receptor to trigger a response?|ligand
"""),
    _fact_pack("Genetics and Evolution", "Life Sciences", "Inheritance, gene expression, mutations, population genetics, and natural selection.", 35, """
What molecule encodes hereditary information in most organisms?|DNA
What location on a chromosome contains a gene?|locus
What alternative form of a gene is called?|allele
An organism with two identical alleles is what?|homozygous
An organism with two different alleles is what?|heterozygous
What trait is expressed in a heterozygote by a dominant allele?|dominant trait
What observable characteristic is a phenotype?|phenotype
What genetic constitution is a genotype?|genotype
What cross involves one gene with two alleles?|monohybrid cross
What cross involves two independent genes?|dihybrid cross
What principle separates alleles into gametes during meiosis?|segmentation
What principle states different gene pairs assort independently if unlinked?|independent assortment
What inheritance shows both alleles in a heterozygote?|codominance
What inheritance produces an intermediate heterozygous phenotype?|incomplete dominance
What genes are carried on sex chromosomes?|sex-linked genes
What process makes RNA from a DNA template?|transcription
What process makes protein from an mRNA template?|translation
What three-base RNA sequence specifies an amino acid?|codon
What permanent change in DNA is a mutation?|mutation
What mechanism favors heritable traits that improve reproductive success?|natural selection
What random change in allele frequencies is genetic drift?|genetic drift
What movement of alleles among populations is gene flow?|gene flow
What event is a founder population separated from a larger source population?|founder effect
What field models allele frequencies across populations over time?|population genetics
What concept defines species by reproductive isolation?|biological species concept
"""),
    _fact_pack("Human Anatomy and Physiology", "Life Sciences", "Tissues, organ systems, homeostasis, circulation, respiration, and nerves.", 35, """
What tissue carries electrical impulses between body regions?|nervous tissue
What tissue contracts to produce movement?|muscle tissue
What tissue covers surfaces and lines cavities?|epithelial tissue
What tissue supports and connects structures?|connective tissue
What organ pumps blood through the circulation?|heart
What blood vessels carry blood away from the heart?|arteries
What blood vessels return blood to the heart?|veins
What tiny vessels exchange gases and nutrients with tissues?|capillaries
What chamber receives oxygen-poor blood from the body?|right atrium
What chamber pumps oxygen-rich blood into the aorta?|left ventricle
What protein in red blood cells binds oxygen?|hemoglobin
What organs exchange oxygen and carbon dioxide?|lungs
What muscle contracts to expand the thoracic cavity during inhalation?|diaphragm
What organ filters blood and produces urine?|kidney
What functional kidney unit filters blood and adjusts urine?|nephron
What organ produces insulin and digestive enzymes?|pancreas
What organ produces bile and processes nutrients?|liver
What system transmits fast electrical and chemical signals?|nervous system
What system uses hormones transported in blood?|endocrine system
What feedback reverses a deviation from a set point?|negative feedback
What feedback amplifies an initial deviation?|positive feedback
What cell forms the myelin insulation around axons in the CNS?|oligodendrocyte
What junction allows chemical transmission from neuron to target cell?|synapse
What brain part coordinates balance and posture?|cerebellum
What brain region controls many autonomic and endocrine functions?|hypothalamus
"""),
    _fact_pack("Ecology and the Environment", "Life Sciences", "Populations, communities, ecosystems, nutrient cycles, biodiversity, and conservation.", 35, """
What term describes a group of organisms of the same species in an area?|population
What term describes populations of different species in an area?|community
What term combines a community with its physical environment?|ecosystem
What level includes all ecosystems on Earth?|biosphere
What species produces energy by photosynthesis or chemosynthesis?|producer
What organism obtains energy by consuming other organisms?|consumer
What organism decomposes dead organic matter?|decomposer
What linear feeding relationship is a food chain?|food chain
What interconnected feeding relationships form a food web?|food web
What step in a food chain is a trophic level?|trophic level
What growth pattern levels off at carrying capacity?|logistic growth
What growth pattern is unrestricted under ideal conditions?|exponential growth
What maximum population an environment supports is carrying capacity?|carrying capacity
What interaction benefits both species?|mutualism
What interaction benefits one species and harms another?|predation or parasitism
What interaction harms both competing species?|competition
What role a species has in an environment is a niche?|niche
What process moves carbon among organisms and the atmosphere?|carbon cycle
What cycle converts atmospheric nitrogen into usable forms?|nitrogen cycle
What cycle moves water through evaporation, precipitation, and runoff?|hydrologic cycle
What term describes variety among genes, species, and ecosystems?|biodiversity
What primary impact reduces habitat suitability for many species?|habitat loss
What species disproportionately affects community structure?|keystone species
What process accumulates pollutants toward higher trophic levels?|biomagnification
What practice maintains resources for long-term use and ecological health?|conservation
"""),
    _fact_pack("Classical Mechanics", "Physics & Chemistry", "Motion, Newton's laws, energy, momentum, waves, and rotational motion.", 40, """
What quantity is change in position divided by elapsed time?|velocity
What quantity is change in velocity divided by elapsed time?|acceleration
What law states force equals mass times acceleration?|Newton's second law
What law states equal and opposite forces act in interaction pairs?|Newton's third law
What law states an object keeps constant velocity unless acted on by net force?|Newton's first law
What force opposes relative sliding or intended sliding at surfaces?|friction
What force acts perpendicular to a contact surface?|normal force
What quantity is mass times velocity?|momentum
What quantity is force times time?|impulse
What quantity is conserved in an isolated system with no external impulse?|momentum
What quantity is force times displacement in the direction of force?|work
What quantity is one joule per second?|watt
What energy depends on an object's height in a gravitational field?|gravitational potential energy
What energy depends on an object's speed?|kinetic energy
What theorem states net work equals change in kinetic energy?|work-energy theorem
What force keeps an object moving in a circle toward the center?|centripetal force
What quantity is mass times rotational velocity distribution about an axis?|moment of inertia
What quantity is torque times angular displacement?|rotational work
What quantity is moment of inertia times angular velocity?|angular momentum
What rotational effect is force times perpendicular lever arm?|torque
What simple harmonic quantity restores displacement toward equilibrium?|restoring force
What relationship is T = 2π√(L/g) for a small-angle pendulum?|pendulum period
What wave property is cycles per second?|frequency
What wave relationship is speed equals frequency times wavelength?|wave speed
What principle adds overlapping waves by displacement?|superposition
"""),
    _fact_pack("Electricity and Magnetism", "Physics & Chemistry", "Charge, circuits, fields, induction, and electromagnetic waves.", 40, """
What quantity is electric charge divided by time?|current
What law relates voltage, current, and resistance?|Ohm's law
What is the unit of electric resistance?|ohm
What is the unit of electric current?|ampere
What is the unit of electric potential difference?|volt
What is the unit of electric charge?|coulomb
What law gives force between two stationary point charges?|Coulomb's law
What field quantity equals force per unit charge?|electric field
What potential-energy change per unit charge is voltage?|potential difference
What circuit elements have the same current in series?|series elements
What circuit elements have the same voltage across branches?|parallel elements
What total resistance is R1 + R2 for ideal series resistors?|series resistance
What total resistance obeys 1/R = 1/R1 + 1/R2 for parallel resistors?|parallel resistance
What law conserves charge at a circuit junction?|Kirchhoff's current law
What law conserves energy around a closed circuit loop?|Kirchhoff's voltage law
What magnetic force is charge times velocity cross magnetic field?|Lorentz force
What rule gives a current-carrying wire's magnetic field direction?|right-hand rule
What effect produces an emf from changing magnetic flux?|electromagnetic induction
What law gives the induced emf as negative flux change per time?|Faraday's law
What law opposes the change causing an induced current?|Lenz's law
What field component stores energy in a capacitor?|electric field
What field component stores energy in an inductor?|magnetic field
What device steps AC voltage by magnetic induction?|transformer
What wave does a changing electric field produce together with a magnetic field?|electromagnetic wave
What constant is the speed of light in vacuum?|3.00 x 10^8 m/s
"""),
    _fact_pack("Modern and Thermal Physics", "Physics & Chemistry", "Heat, thermodynamics, relativity, quanta, and atomic models.", 40, """
What law of thermodynamics states energy is conserved?|first law
What law states entropy of an isolated system tends not to decrease?|second law
What law says a system at absolute temperature zero has minimum entropy?|third law
What law says two systems in equilibrium with a third are mutually in equilibrium?|zeroth law
What quantity measures average translational kinetic energy of particles?|temperature
What energy transfer occurs solely because of temperature difference?|heat
What process occurs at constant pressure?|isobaric
What process occurs at constant volume?|isochoric
What process occurs at constant temperature for an ideal gas?|isothermal
What process occurs without heat exchange?|adiabatic
What ideal-gas relationship is PV=nRT?|ideal gas law
What thermal property is energy needed to raise a substance's temperature?|specific heat capacity
What phase change is liquid to gas?|vaporization
What phase change is gas to liquid?|condensation
What wave-particle description models light as photons?|quantum model
What constant relates photon energy to frequency?|Planck's constant
What effect ejects electrons after light above threshold frequency shines on a metal?|photoelectric effect
What principle forbids two identical fermions occupying the same quantum state?|Pauli exclusion principle
What model places electrons in quantized orbits around a nucleus?|Bohr model
What equation governs the nonrelativistic quantum wavefunction?|Schrodinger equation
What theory states c is invariant and simultaneity is frame-dependent?|special relativity
What relativistic quantity is gamma times rest mass times c^2?|total energy
What equation relates mass and rest energy?|E = mc^2
What thermal radiation is emitted by an idealized perfect absorber?|blackbody radiation
What quantity is the uncertainty in position and momentum constrained by h-bar?|Heisenberg uncertainty principle
"""),
    _fact_pack("Atomic and Molecular Chemistry", "Physics & Chemistry", "Atomic structure, bonding, stoichiometry, states, and periodic trends.", 40, """
What subatomic particle has positive charge in the nucleus?|proton
What subatomic particle has no charge in the nucleus?|neutron
What subatomic particle has negative charge around the nucleus?|electron
What number equals the number of protons in an atom?|atomic number
What number equals protons plus neutrons?|mass number
What atoms of the same element differ in neutron number?|isotopes
What horizontal row in the periodic table is a period?|period
What vertical column shares similar valence-electron patterns?|group
What trend generally increases across a period for attracting electrons in a bond?|electronegativity
What trend generally decreases across a period for atomic size?|atomic radius
What bond forms by electron sharing?|covalent bond
What bond forms by electrostatic attraction after electron transfer?|ionic bond
What bond consists of nuclei attracted to delocalized electrons?|metallic bond
What formula represents the simplest whole-number ratio of atoms?|empirical formula
What formula gives the actual number of atoms in a molecule?|molecular formula
What unit contains Avogadro's number of particles?|mole
What is Avogadro's constant approximately?|6.022 x 10^23 mol^-1
What reactant is consumed first and limits product amount?|limiting reactant
What is actual yield divided by theoretical yield times 100?|percent yield
What law states total mass remains constant in a closed reaction?|conservation of mass
What substance donates protons in the Brønsted-Lowry model?|acid
What substance accepts protons in the Brønsted-Lowry model?|base
What pH is neutral for pure water at 25°C?|7
What law relates gas pressure and volume at constant temperature?|Boyle's law
What intermolecular force can occur between any atoms or molecules?|London dispersion force
"""),
    _fact_pack("Engineering Statics and Dynamics", "Engineering Fundamentals", "Force systems, equilibrium, structures, kinematics, and system dynamics.", 35, """
What force sum is zero at static equilibrium?|net force
What moment sum is zero at static equilibrium?|net moment
What physical support prevents translation in two directions and rotation?|fixed support
What support allows rotation and translation along one direction?|roller support
What structure of two-force members arranged at joints is a truss?|truss
What truss method resolves joint forces using equilibrium?|method of joints
What truss method cuts sections to solve member forces?|method of sections
What force acts on an object without direct contact?|body force
What force is transmitted through a rope or cable?|tension
What beam reaction is internal shear at a cut?|shear force
What beam property is internal moment at a cut?|bending moment
What diagram plots shear along a beam axis?|shear-force diagram
What diagram plots internal moment along a beam axis?|bending-moment diagram
What location is where distributed force resultant acts?|centroid
What quantity measures resistance to area distribution about an axis?|second moment of area
What quantity describes mass distribution about a rotation axis?|moment of inertia
What motion has changing position but zero angular motion?|translation
What motion changes orientation around an axis?|rotation
What kinematic equation has constant acceleration and linear displacement?|s = s0 + v0t + 1/2at^2
What quantity is derivative of angular position?|angular velocity
What quantity is derivative of angular velocity?|angular acceleration
What relation converts linear speed to angular speed at a radius?|v = ωr
What system response decays to equilibrium without oscillation in overdamping?|overdamped
What system response oscillates while amplitude decreases?|underdamped
What system response repeats without damping under ideal conditions?|free vibration
"""),
    _fact_pack("Materials and Manufacturing", "Engineering Fundamentals", "Mechanical properties, processing, phase diagrams, inspection, and quality.", 35, """
What property measures resistance to elastic deformation?|modulus of elasticity
What stress is force divided by original cross-sectional area?|engineering stress
What strain is change in length divided by original length?|engineering strain
What stress limit separates elastic and plastic behavior?|yield strength
What stress is maximum before fracture on a conventional curve?|ultimate tensile strength
What property measures energy absorbed before fracture?|toughness
What property measures resistance to localized surface indentation?|hardness
What property is ability to deform without fracture?|ductility
What property is likelihood to fracture with little plastic deformation?|brittleness
What fatigue limit describes repeated-load survival for a material?|endurance limit
What phase diagram maps phases for temperature and composition?|binary phase diagram
What horizontal line denotes equilibrium phase composition at a temperature?|tie line
What process reheats steel to change hardness and toughness?|tempering
What process forms a harder surface through rapid cooling?|quenching
What process heats metal below melting for diffusion and softening?|annealing
What casting process pours molten metal into a reusable mold?|die casting
What joining process melts base and filler metal with a pool?|welding
What joining process removes material with a cutting tool?|machining
What additive process builds objects layer by layer?|3D printing
What manufacturing control checks dimensions against specifications?|inspection
What quality metric is defects per million opportunities?|DPMO
What quality method prevents process variation at its source?|Six Sigma
What NDT method uses ultrasound to detect internal flaws?|ultrasonic testing
What NDT method uses magnetic fields to reveal surface defects?|magnetic particle testing
What property measures how readily heat passes through a material?|thermal conductivity
"""),
    _fact_pack("Electrical and Mechatronics Fundamentals", "Engineering Fundamentals", "Sensors, actuators, measurement, control, power, and embedded systems.", 35, """
What analog sensor quantity changes resistance with temperature?|thermistor
What sensor converts mechanical deformation to resistance change?|strain gauge
What sensor converts light to an electrical signal?|photodiode
What sensor converts pressure to electrical output?|pressure transducer
What actuator converts electrical current to rotational motion?|DC motor
What actuator converts fluid pressure to linear motion?|hydraulic cylinder
What actuator provides precise angular or linear position with feedback?|servo
What interface converts a digital word to analog voltage?|DAC
What interface converts analog voltage to a digital word?|ADC
What Nyquist condition requires sample rate at least twice the highest frequency?|Nyquist sampling theorem
What controller combines proportional, integral, and derivative terms?|PID controller
What proportional control term responds to present error?|P term
What integral control term removes persistent steady-state error?|I term
What derivative control term anticipates error change?|D term
What feedback signal is compared with a desired setpoint?|measured output
What system block computes the control action?|controller
What system block applies command to the process?|actuator
What graph plots output magnitude versus input frequency?|frequency response
What control stability result has no output pole in the right half-plane?|stable system
What embedded system level represents a binary voltage state?|digital logic
What code structure runs once to initialize hardware?|setup routine
What code structure repeats continuously in an Arduino-style program?|loop routine
What bus standard is commonly used for short-range serial sensor communication?|I2C
What bus protocol uses separate MOSI, MISO, SCLK, and CS lines?|SPI
What safety mechanism automatically stops motion when a fault occurs?|emergency stop
"""),
    _fact_pack("Academic Reading and Grammar", "Academic English & Research Skills", "Sentence meaning, grammar, argument structure, and academic vocabulary.", 35, """
What sentence element performs the action or exists in a stated relation?|subject
What sentence element expresses action or state?|predicate
What word or phrase modifies a noun or pronoun?|adjective
What word or phrase describes a verb, adjective, or another adverb?|adverb
What clause has a subject and predicate and can stand alone?|independent clause
What clause depends on a main clause to complete its meaning?|dependent clause
What pronoun refers to an earlier noun in a sentence?|relative pronoun
What verb form shows a completed action with present relevance?|present perfect
What verb form shows an action continuing before a point or until now?|present perfect continuous
What verb form places an action before a past reference point?|past perfect
What conditional describes a likely future result if a condition occurs?|first conditional
What conditional describes an imaginary present or future condition?|second conditional
What conditional describes an unreal past condition and result?|third conditional
What essay part states the central position or argument?|thesis statement
What evidence directly supports a claim but is brief and carefully introduced?|quotation
What evidence summarizes a source in the writer's own words?|paraphrase
What revision improves word choice and avoids vague terms?|lexical revision
What revision changes sentence structure and length for clarity?|syntactic revision
What word indicates uncertainty, degree, or limitation in academic prose?|hedge
What transition contrasts one idea with another?|however
What transition introduces an additional point?|furthermore
What transition shows cause or reason?|because
What transition explains a consequence?|therefore
What reading strategy identifies the main claim and supporting reasons?|active reading
What reference to a word's meaning in context is contextual inference?|context clue
"""),
    _fact_pack("Research Methods and Citation", "Academic English & Research Skills", "Source evaluation, study design, data ethics, citation, and scholarly writing.", 35, """
What research question can be investigated with evidence?|empirical question
What preliminary explanation is tested in a study?|hypothesis
What variable is deliberately manipulated in an experiment?|independent variable
What variable is measured as the outcome of a treatment?|dependent variable
What variable may provide an alternative explanation for an observed relationship?|confounding variable
What study observes variables without assigning treatments?|observational study
What study assigns participants or units to treatments?|experiment
What group receives no treatment or receives a standard comparator?|control group
What design assigns subjects randomly to conditions?|randomized experiment
What selection bias occurs before or during sampling?|selection bias
What bias occurs when measurement does not reflect the construct?|measurement bias
What source was created by the person who observed or collected data?|primary source
What source summarizes or interprets primary evidence?|secondary source
What method collects data from a small subset to estimate a population?|survey sampling
What measure of peer-reviewed publication quality indexes citations?|impact factor
What database search term joins concepts and requires both terms?|AND
What database search term joins concepts and requires either term?|OR
What database operator excludes a term from results?|NOT
What citation style commonly uses author-date in-text citations?|APA
What citation style commonly uses numbered footnotes or endnotes in many humanities fields?|Chicago
What source identification is a persistent article or object identifier?|DOI
What ethical approval is needed before research involving human participants?|institutional review board
What principle obtains informed permission before participation?|informed consent
What practice allows others to verify and reuse research data and code?|open research
What ethical problem presents others' work as one's own?|plagiarism
"""),
    _fact_pack("Personal and Social Development", "Social Sciences & General Education", "Psychology, sociology, identity, ethics, media literacy, and civic participation.", 35, """
What part of psychology studies mental processes and behavior?|psychology
What approach examines behavior within groups and institutions?|sociological perspective
What learned pattern of behavior and belief is culture?|culture
What expected behavior assigned to a social position is a role?|social role
What group membership provides shared identity and belonging?|social identity
What process of learning norms and values across life is socialization?|socialization
What mental shortcut judges by resemblance to a prototype?|representative heuristic
What bias favors information that confirms existing beliefs?|confirmation bias
What bias overweights initial information in later judgment?|anchoring
What process changes attitudes or behavior through communication?|persuasion
What stress response mobilizes immediate bodily resources?|fight-or-flight response
What coping addresses the source of stress directly?|problem-focused coping
What coping manages emotional response to a stressor?|emotion-focused coping
What mindset views ability as improvable through effort?|growth mindset
What theory proposes physiological, safety, social, esteem, and growth needs?|Maslow's hierarchy
What moral approach prioritizes duties and rules?|deontological ethics
What moral approach weighs benefits and harms for outcomes?|utilitarian ethics
What moral approach asks what character virtues a person should cultivate?|virtue ethics
What civic process chooses representatives by voting?|election
What agreement among citizens defines a social contract?|social contract
What principle checks whether authority is constrained by law?|rule of law
What democratic principle protects minority rights and due process?|constitutionalism
What media skill verifies a source, claim, evidence, and motive?|media literacy
What logical flaw attacks a person instead of an argument?|ad hominem
What logical flaw assumes the conclusion within a premise?|circular reasoning
"""),
    _fact_pack("JEE Mathematics Assessment", "Personal JEE Preparation", "A personal mixed-math diagnostic covering algebra, calculus, coordinate geometry, vectors, and probability.", 50, """
If z = 3 + 4i, what is |z|?|5
What is i^2?|-1
What are the roots of x^2 - 5x + 6 = 0?|x = 2 and x = 3
What is the vertex x-coordinate of y = ax^2 + bx + c?|-b/(2a)
What is the value of binomial coefficient 6 choose 2?|15
What is the sum of first n natural numbers?|n(n+1)/2
What is the sum of first n odd numbers?|n^2
What is cos^2 x + sin^2 x?|1
What is sin 2x in terms of sin x and cos x?|2 sin x cos x
What is cos 2x in terms of cos x?|2 cos^2 x - 1
What is tan(A+B)?|(tan A + tan B)/(1 - tan A tan B)
What is the general solution of sin x = 0?|nπ
What is the general solution of cos x = 1?|2nπ
What is the distance between (x1,y1) and (x2,y2)?|sqrt((x2-x1)^2+(y2-y1)^2)
What is the slope of a line through (x1,y1) and (x2,y2)?|(y2-y1)/(x2-x1)
What is the equation of a circle centered at (h,k) with radius r?|(x-h)^2+(y-k)^2=r^2
What conic is x^2/a^2 + y^2/b^2 = 1?|ellipse
What conic is y^2 = 4ax?|parabola
What conic is x^2/a^2 - y^2/b^2 = 1?|hyperbola
What is the dot product of (a,b) and (c,d)?|ac+bd
What condition makes two vectors perpendicular?|dot product equals zero
What is the magnitude of vector (3,4,12)?|13
What is the derivative of x sin x?|sin x + x cos x
What is the derivative of ln(sin x)?|cot x
What is d/dx tan^-1 x?|1/(1+x^2)
What is d/dx x^x?|x^x(ln x + 1)
What is the integral of 1/(1+x^2) dx?|tan^-1 x + C
What is the integral of sin x dx?|-cos x + C
What is the integral of e^(2x) dx?|e^(2x)/2 + C
What substitution is common for an integral containing sqrt(a^2-x^2)?|x=a sin theta
What is the area under y=x^2 from 0 to 2?|8/3
What is the limit of sin x/x as x approaches 0?|1
What is the limit of (1+1/n)^n as n approaches infinity?|e
What condition is necessary for a differentiable function to have a local extremum?|f'(x)=0 or undefined
What test distinguishes local maxima with f''(x)<0?|second derivative test
What matrix operation swaps rows and columns?|transpose
What determinant of [[a,b],[c,d]] is ad-bc?|determinant
A matrix with inverse is called what?|invertible
What rank of an identity matrix in R^n is n?|rank
What probability of an impossible event is 0?|0
What probability of a certain event is 1?|1
What distribution gives probability C(n,r)p^r(1-p)^(n-r)?|binomial distribution
What mean equals np for a binomial distribution?|np
What variance equals np(1-p) for a binomial distribution?|np(1-p)
What is P(A^c) if P(A)=0.3?|0.7
For mutually exclusive A and B, what is P(A or B)?|P(A)+P(B)
For independent A and B, what is P(A and B)?|P(A)P(B)
What ordered sample count is nPr=n!/(n-r)!?|permutation count
What count of r selections without order is nCr?|combination count
What expected value is sum xP(x) over outcomes?|expectation
What mean of a geometric distribution with success probability p is 1/p?|1/p
"""),
    _fact_pack("JEE Physics Assessment", "Personal JEE Preparation", "A personal JEE diagnostic in mechanics, waves, electricity, optics, and modern physics.", 50, """
What equation is v = u + at?|kinematic velocity relation
What equation is s = ut + 1/2at^2?|kinematic displacement relation
What relation is v^2 = u^2 + 2as?|kinematic velocity-displacement relation
What vector result is force divided by mass?|acceleration
What force acts toward the center in uniform circular motion?|centripetal force
What angular relation is a = v^2/r?|centripetal acceleration
What work relation is W = F·s for constant force?|work
What power relation is P = dW/dt?|power
What kinetic energy relation is 1/2mv^2?|kinetic energy
What potential energy relation is mgh near Earth's surface?|gravitational potential energy
What collision conserves both momentum and kinetic energy?|elastic collision
What collision conserves momentum but not kinetic energy?|inelastic collision
What torque relation is r × F?|torque
What moment relation is Iα about a fixed axis?|rotational dynamics
What rolling condition relates v and ω without slipping?|v = Rω
What gravitational force law is Gm1m2/r^2?|Newton's law of gravitation
What orbital relation is GM/r^2 = v^2/r?|circular orbit condition
What escape speed from a planet is sqrt(2GM/R)?|sqrt(2GM/R)
What stress relation is force divided by area?|stress
What strain relation is change in length divided by original length?|strain
What Hooke law relation is F = -kx?|spring force
What fluid pressure relation is ρgh for a static fluid?|hydrostatic pressure
What buoyant force equals the weight of displaced fluid?|Archimedes' principle
What continuity relation is A1v1=A2v2 for incompressible flow?|continuity equation
What Bernoulli term is 1/2ρv^2?|dynamic pressure term
What thermal relation is Q=mcΔT?|heat equation
What ideal-gas relation is PV=nRT?|ideal gas equation
What first-law relation is ΔU=Q-W?|first law of thermodynamics
What efficiency of a reversible Carnot engine is 1-Tc/Th?|Carnot efficiency
What wave relation is v=fλ?|wave speed
What superposition relation adds individual wave displacements?|principle of superposition
What interference path difference is nλ for constructive two-source interference?|nλ
What Doppler effect describes frequency change from relative motion?|Doppler shift
What Coulomb force law is kq1q2/r^2?|Coulomb's law
What electric field relation is V/d for uniform field?|E = V/d
What capacitor relation is Q=CV?|capacitance
What capacitor energy relation is 1/2CV^2?|stored energy
What current relation is charge divided by time?|I = Q/t
What resistance relation is V/I?|resistance
What junction rule is sum currents entering equals sum leaving?|Kirchhoff current law
What loop rule is algebraic voltage changes sum to zero?|Kirchhoff voltage law
What magnetic force relation is qvB sin theta?|magnetic Lorentz force
What magnetic force on a current is I(L × B)?|magnetic force on wire
What induced-emf relation is -dΦ/dt?|Faraday's law
What impedance term is 1/(ωC) for a capacitor?|capacitive reactance
What impedance term is ωL for an inductance?|inductive reactance
What lens relation is 1/f=1/v+1/u with sign convention?|thin lens formula
What mirror relation is 1/f=1/v+1/u?|mirror formula
What photon energy relation is hν?|photon energy
What de Broglie relation is h/p?|matter wavelength
What Bohr angular momentum relation is nh/(2π)?|angular momentum quantization
"""),
    _fact_pack("JEE Chemistry Assessment", "Personal JEE Preparation", "A personal JEE diagnostic in physical, inorganic, and organic chemistry.", 50, """
What law states volume and pressure are inversely proportional at constant temperature?|Boyle's law
What law states volume and absolute temperature are proportional at constant pressure?|Charles's law
What gas law combines P, V, n, R, and T?|ideal gas law
What concentration is moles of solute per liter solution?|molarity
What concentration is moles of solute per kilogram solvent?|molality
What mole fraction sum for all components in a mixture is 1?|1
What colligative property lowers vapor pressure by a nonvolatile solute?|relative vapor-pressure lowering
What colligative relation is ΔTf=iKf m?|freezing-point depression
What colligative relation is ΔTb=iKb m?|boiling-point elevation
What osmotic-pressure relation is π=iCRT?|osmotic pressure
What rate law first order has rate=k[A]?|first-order rate law
What integrated first-order relation is ln[A]=-kt+ln[A]0?|first-order integrated law
What half-life relation for first-order kinetics is 0.693/k?|half-life
What Arrhenius relation contains Ea, R, T, and exponential A?|k=Ae^(-Ea/RT)
What catalyst lowers the activation energy and changes reaction pathway?|catalyst
What equilibrium relation is products divided by reactants in powers of coefficients?|K expression
What pH relation is -log10[H+]?|pH
What pOH relation is -log10[OH-]?|pOH
What pH plus pOH at 25°C is 14?|14
What equation relates pH and pKa for a buffer?|Henderson-Hasselbalch
What acid dissociation constant is [H+][A-]/[HA]?|Ka
What base dissociation constant is [BH+][OH-]/[B]?|Kb
What law states ΔG=ΔH-TΔS?|Gibbs free-energy relation
A negative ΔG under given conditions indicates what?|spontaneous reaction
What relation is ΔG°=-RTlnK?|standard Gibbs-energy equilibrium relation
What entropy change for a reversible process is qrev/T?|entropy change
What oxidation process loses electrons?|oxidation
What reduction process gains electrons?|reduction
What electrode process occurs at the anode?|oxidation
What electrode process occurs at the cathode?|reduction
What relation is E°cell=E°cathode-E°anode?|cell potential
What equation gives cell potential at nonstandard conditions?|Nernst equation
What quantum number describes an orbital's principal energy level?|n
What quantum number describes orbital shape?|l
What quantum number describes orbital orientation?|m_l
What quantum number describes electron spin?|m_s
What periodic trend generally decreases down a group for ionization energy?|ionization energy
What trend generally increases across a period for electron affinity magnitude?|electron affinity
What bond angle is approximately 109.5° for tetrahedral geometry?|109.5°
What hybridization corresponds to a tetrahedral carbon?|sp3
What hybridization corresponds to trigonal planar geometry?|sp2
What hybridization corresponds to linear geometry?|sp
What formula gives formal charge as valence minus half bonding minus nonbonding electrons?|formal charge
What isomer differs in spatial arrangement due to restricted rotation?|geometric isomer
What reaction replaces a hydrogen with a halogen in light or heat?|free-radical halogenation
What reaction adds hydrogen across a C=C bond?|hydrogenation
What reaction oxidizes a primary alcohol first to an aldehyde?|partial oxidation
What reaction converts a carboxylic acid and alcohol to an ester?|esterification
What reaction splits a polymer or biomolecule by adding water?|hydrolysis
What group -C≡N is a nitrile?|nitrile
What test distinguishes aldehydes by forming a silver mirror?|Tollens' test
What test distinguishes unsaturated compounds by decolorizing bromine?|bromine test
"""),
]
