function toggleSidebar() {
    const sidebar = document.getElementById("appSidebar");
    const overlay = document.querySelector(".sidebar-overlay");

    if (sidebar && overlay) {
        sidebar.classList.toggle("active");
        overlay.classList.toggle("active");
    }
}

function addRow() {
    let items = document.getElementById("items");
    let firstRow = document.querySelector(".bill-row");

    if (items && firstRow) {
        let newRow = firstRow.cloneNode(true);
        let input = newRow.querySelector("input");

        if (input) {
            input.value = 1;
        }

        items.appendChild(newRow);
    }
}

function startVoice() {
    if (!("webkitSpeechRecognition" in window)) {
        alert("Voice recognition not supported in this browser");
        return;
    }

    const recognition = new webkitSpeechRecognition();
    recognition.lang = "en-US";
    recognition.start();

    recognition.onresult = function (event) {
        let voiceText = event.results[0][0].transcript;
        let textarea = document.querySelector(".ai-question");

        if (textarea) {
            textarea.value = voiceText;
            textarea.focus();
        }
    };

    recognition.onerror = function () {
        alert("Voice recognition error");
    };
}

document.addEventListener("DOMContentLoaded", function () {

    const textarea = document.querySelector(".ai-question");
    const suggestions = document.querySelectorAll(".suggestion-item");

    suggestions.forEach(item => {
        item.addEventListener("click", function () {
            if (textarea) {
                textarea.value = this.innerText;
                textarea.focus();
            }
        });
    });

    const cards = document.querySelectorAll(".card");

    cards.forEach((card, index) => {
        card.style.opacity = "0";
        card.style.transform = "translateY(20px)";

        setTimeout(() => {
            card.style.transition = "0.5s";
            card.style.opacity = "1";
            card.style.transform = "translateY(0)";
        }, index * 100);
    });

    createSalesBarChart();
    createSalesDonutChart();
    createDemandChart();
    createGrowthGaugeChart();
    createProfitMeterChart();
});

function safeJSON(value) {
    try {
        return JSON.parse(value);
    } catch {
        return [];
    }
}

function createSalesBarChart() {
    const canvas = document.getElementById("salesBarChart");

    if (!canvas) return;

    const labels = safeJSON(canvas.dataset.labels);
    const values = safeJSON(canvas.dataset.values);

    new Chart(canvas, {
        type: "bar",
        data: {
            labels: labels,
            datasets: [{
                label: "Units Sold",
                data: values,
                borderWidth: 1
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false
        }
    });
}

function createSalesDonutChart() {
    const canvas = document.getElementById("salesDonutChart");

    if (!canvas) return;

    const labels = safeJSON(canvas.dataset.labels);
    const values = safeJSON(canvas.dataset.values);

    new Chart(canvas, {
        type: "doughnut",
        data: {
            labels: labels,
            datasets: [{
                label: "Sales Share",
                data: values
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false
        }
    });
}

function createDemandChart() {
    const canvas = document.getElementById("demandChart");

    if (!canvas) return;

    const high = Number(canvas.dataset.high || 0);
    const medium = Number(canvas.dataset.medium || 0);
    const low = Number(canvas.dataset.low || 0);

    new Chart(canvas, {
        type: "doughnut",
        data: {
            labels: ["High Demand", "Medium Demand", "Low Demand"],
            datasets: [{
                label: "Demand",
                data: [high, medium, low]
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false
        }
    });
}

function createGrowthGaugeChart() {
    const canvas = document.getElementById("growthGaugeChart");

    if (!canvas) return;

    const score = Number(canvas.dataset.score || 0);

    new Chart(canvas, {
        type: "doughnut",
        data: {
            labels: ["Growth", "Remaining"],
            datasets: [{
                label: "Business Growth",
                data: [score, Math.max(100 - score, 0)]
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            circumference: 180,
            rotation: 270
        }
    });
}

function createProfitMeterChart() {
    const canvas = document.getElementById("profitMeterChart");

    if (!canvas) return;

    const profit = Number(canvas.dataset.profit || 0);

    new Chart(canvas, {
        type: "bar",
        data: {
            labels: ["Profit Meter"],
            datasets: [{
                label: "Profit Score",
                data: [profit],
                borderWidth: 1
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false
        }
    });
}