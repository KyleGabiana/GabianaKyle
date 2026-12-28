(() => {
    const storageKey = "cec-library-admin-transactions";
    const transactionTypes = ["Book Checkout", "Book Return", "Renewal", "Overdue Return"];
    const statusByType = {
        "Book Checkout": "Checked Out",
        "Book Return": "Returned",
        Renewal: "Renewed",
        "Overdue Return": "Overdue",
    };
    const demoBorrowers = [
        { name: "Mark Joshua Santos", id: "2022-0145" },
        { name: "Sofia Marie Lim", id: "2023-0892" },
        { name: "David Reyes", id: "2021-0561" },
        { name: "Angela Cruz", id: "2022-0312" },
        { name: "Kyle Santos", id: "2022-0481" },
        { name: "Jordan Lee", id: "2020-0100" },
    ];
    const demoBooks = [
        "Philippine History & Culture",
        "Introduction to Python Programming",
        "Fundamentals of Engineering",
        "World Literature & Composition",
        "Data Structures & Algorithms",
        "Foundations of Biology",
        "Database Systems Essentials",
        "Web Development Principles",
        "Computer Networking Basics",
    ];
    let records = [];

    function dateOffset(daysAgo, hour, minute) {
        const date = new Date();
        date.setDate(date.getDate() - daysAgo);
        date.setHours(hour, minute, 0, 0);
        return date.toISOString();
    }

    function createSampleTransactions() {
        const sample = [
            {
                id: "CEC-TX-SAMPLE-001",
                transaction: "Book Return",
                borrowerName: "Mark Joshua Santos",
                borrowerId: "2022-0145",
                item: "Philippine History & Culture",
                isbn: "9780000000001",
                status: "Returned",
                date: dateOffset(0, 14, 45),
            },
            {
                id: "CEC-TX-SAMPLE-002",
                transaction: "Book Checkout",
                borrowerName: "Sofia Marie Lim",
                borrowerId: "2023-0892",
                item: "Introduction to Python Programming",
                isbn: "9780000000002",
                status: "Checked Out",
                date: dateOffset(0, 13, 15),
            },
            {
                id: "CEC-TX-SAMPLE-003",
                transaction: "Book Checkout",
                borrowerName: "David Reyes",
                borrowerId: "2021-0561",
                item: "Fundamentals of Engineering",
                isbn: "9780000000003",
                status: "Checked Out",
                date: dateOffset(0, 11, 30),
            },
            {
                id: "CEC-TX-SAMPLE-004",
                transaction: "Overdue Return",
                borrowerName: "Angela Cruz",
                borrowerId: "2022-0312",
                item: "World Literature & Composition",
                isbn: "9780000000004",
                status: "Overdue",
                date: dateOffset(1, 16, 0),
            },
        ];
        for (let index = 0; index < 138; index += 1) {
            const type = transactionTypes[index % transactionTypes.length];
            const borrower = demoBorrowers[(index + 2) % demoBorrowers.length];
            sample.push({
                id: `CEC-TX-DEMO-${String(index + 1).padStart(3, "0")}`,
                transaction: type,
                borrowerName: borrower.name,
                borrowerId: borrower.id,
                item: demoBooks[(index + 4) % demoBooks.length],
                status: statusByType[type],
                date: dateOffset(2 + Math.floor(index / 4), 15 - (index % 4) * 2, (index * 13) % 60),
            });
        }
        return sample;
    }

    function validateTransactions(value) {
        if (!Array.isArray(value)) {
            throw new Error("The sample transaction data must be a list.");
        }
        const seenIds = new Set();
        const invalid = value.some((record) => {
            if (
                !record
                || typeof record.id !== "string"
                || !record.id
                || seenIds.has(record.id)
                || !transactionTypes.includes(record.transaction)
                || typeof record.borrowerName !== "string"
                || typeof record.borrowerId !== "string"
                || typeof record.item !== "string"
                || record.status !== statusByType[record.transaction]
                || typeof record.date !== "string"
                || Number.isNaN(new Date(record.date).getTime())
            ) {
                return true;
            }
            seenIds.add(record.id);
            return false;
        });
        if (invalid) {
            throw new Error("The sample transaction data contains an invalid or duplicate record.");
        }
        return value;
    }

    function readStoredTransactions() {
        const serialized = window.localStorage.getItem(storageKey);
        if (serialized === null) {
            records = createSampleTransactions();
            window.localStorage.setItem(storageKey, JSON.stringify(records));
            return;
        }
        records = validateTransactions(JSON.parse(serialized));
    }

    function newestFirst() {
        return [...records].sort((first, second) => (
            new Date(second.date).getTime() - new Date(first.date).getTime()
        ));
    }

    function add(record) {
        validateTransactions([record]);
        if (records.some((existing) => (
            existing.id === record.id
            || (record.sourceReference && existing.sourceReference === record.sourceReference)
        ))) return false;
        records = [record, ...records];
        window.localStorage.setItem(storageKey, JSON.stringify(records));
        window.dispatchEvent(new CustomEvent("cec-transactions-updated"));
        return true;
    }

    readStoredTransactions();
    window.addEventListener("storage", (event) => {
        if (event.key !== storageKey) return;
        readStoredTransactions();
        window.dispatchEvent(new CustomEvent("cec-transactions-updated"));
    });

    window.CecLibraryTransactions = {
        count: () => records.length,
        list: newestFirst,
        add,
    };
})();
