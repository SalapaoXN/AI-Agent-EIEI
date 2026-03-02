async function handleAnalyze() {
    const input = document.getElementById('questionInput');
    const question = input.value.trim();
    if (!question) return;

    // Loading State
    document.getElementById('sqlBox').innerText = "-- Thinking...";
    document.getElementById('insightBox').innerText = "Processing your request...";

    try {
        const response = await fetch(`http://127.0.0.1:8000/api/analyze?question=${encodeURIComponent(question)}`);
        const result = await response.json();

        // 1. Update SQL and Insight
        document.getElementById('sqlBox').innerText = result.sql || "-- No SQL generated";
        document.getElementById('insightBox').innerText = result.explanation || "No insight available.";

        // 2. Render Table
        renderTable(result.data);

        // 3. Render Chart (If Altair/Vega-Lite spec exists)
        if (result.chart_spec && result.data.length > 0) {
            // Note: If your agent returns Python code, you must modify the prompt 
            // to return JSON spec instead for pure JS visualization.
            try {
                const spec = JSON.parse(result.chart_spec);
                vegaEmbed('#chartContainer', spec);
            } catch (e) {
                document.getElementById('chartContainer').innerHTML = `<p class="text-red-500">Chart Error: ${e.message}</p>`;
            }
        }
    } catch (error) {
        console.error(error);
        document.getElementById('insightBox').innerText = "Error connecting to backend.";
    }
}

function renderTable(data) {
    const table = document.getElementById('dataTable');
    if (!data || data.length === 0) {
        table.innerHTML = '<p class="p-4 text-gray-500">No data returned.</p>';
        return;
    }

    const headers = Object.keys(data[0]);
    let html = `<thead class="bg-black text-orange-500 uppercase tracking-tighter"><tr>`;
    headers.forEach(h => html += `<th class="px-4 py-3 border-b border-gray-800">${h}</th>`);
    html += `</tr></thead><tbody class="divide-y divide-gray-800">`;

    data.forEach(row => {
        html += `<tr class="hover:bg-white/5 transition-colors">`;
        headers.forEach(h => html += `<td class="px-4 py-2 text-gray-400">${row[h]}</td>`);
        html += `</tr>`;
    });

    html += `</tbody>`;
    table.innerHTML = html;
}