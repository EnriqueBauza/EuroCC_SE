<?php
/*
Plugin Name: Expert Finder
Description: A search tool for finding experts and their merits
Version: 1.0
Author: Your Name
*/

// Create a shortcode [expert-finder] to display the tool
function expert_finder_shortcode() {
    // Start output buffering to capture HTML content
    ob_start();
    ?>
    
    <!-- Main container with unique class to prevent conflicts -->
    <div class="expert-finder-container">
        <div class="container">
            <h1>Expert Finder</h1>
            <div class="search-box">
                <input type="text" id="searchInput" placeholder="Enter your search...">
                <button onclick="realizarBusqueda()">Search</button>
            </div>
            <div id="results"></div>
        </div>
    </div>

    <!-- JavaScript functionality -->
    <script>
        const expertoMapping = {
            "cesga": "Centro de Supercomputación de Galicia (CESGA)",
            "bifi": "Instituto de Biocomputación y Física de Sistemas Complejos (BIFI)",
            "scayle": "Centro de Supercomputación de Castilla y León (SCAYLE)",
            "bsc": "Barcelona Supercomputing Center - Centro Nacional de Supercomputación (BSC-CNS)",
            "unican": "Universidad de Cantabria"
        };

        const expertPageMapping = {
            "cesga": "https://www.cesga.es/",
            "bifi": "https://bifi.es/",
            "scayle": "https://www.scayle.es/",
            "bsc": "https://www.bsc.es/",
            "unican": "https://www.unican.es/"
        };

        async function realizarBusqueda() {
            const query = document.getElementById("searchInput").value;

            try {
                const response = await fetch(`http://193.146.117.193:9200/search/${encodeURIComponent(query)}`, {
                    method: 'GET',
                    headers: { 'Content-Type': 'application/json' }
                });

                if (!response.ok) throw new Error('Error in API request');

                const data = await response.json();
                renderResults(data.experts);
            } catch (error) {
                console.error("Error fetching results:", error);
            }
        }

        function renderResults(experts) {
            const resultsDiv = document.getElementById("results");
            resultsDiv.innerHTML = '';

            experts.forEach((expertData, index) => {
                const expertName = expertoMapping[expertData.expert] || expertData.expert;
                const expertPage = expertPageMapping[expertData.expert];

                const expertItem = document.createElement("div");
                expertItem.className = "expert-item";

                expertItem.innerHTML = `
                    <div class="expert-header" onclick="toggleMerits(${index})">
                        <div>
                            <h2>${expertName}</h2>
                            ${expertPage ? `<a href="${expertPage}" class="visit-page" target="_blank" onclick="event.stopPropagation()">Visit Page</a>` : ''}
                        </div>
                        <span class="arrow collapsed" id="arrow-${index}">▶</span>
                    </div>
                    <ul class="merits-list" id="merits-${index}">
                        ${expertData.merits.map(merit => `
                            <li>
                                <h3>${merit.title}</h3>
                                <p><strong>Type:</strong> ${merit.type}</p>
                                <p><strong>Date:</strong> ${merit.year}</p>
                                <a href="${merit.url}" target="_blank">See more...</a>
                            </li>
                        `).join('')}
                    </ul>
                `;
                resultsDiv.appendChild(expertItem);
            });
        }

        function toggleMerits(index) {
            const meritsList = document.getElementById(`merits-${index}`);
            const arrow = document.getElementById(`arrow-${index}`);

            const isCollapsed = meritsList.style.display === "none" || meritsList.style.display === "";
            meritsList.style.display = isCollapsed ? "block" : "none";

            if (isCollapsed) {
                arrow.classList.remove("collapsed");
                arrow.classList.add("expanded");
            } else {
                arrow.classList.remove("expanded");
                arrow.classList.add("collapsed");
            }
        }
    </script>
    
    <?php
    // Return the buffered content
    return ob_get_clean();
}
add_shortcode('expert-finder', 'expert_finder_shortcode');

// Add custom CSS to the site's header
function expert_finder_styles() {
    ?>
    <style>
        .expert-finder-container .container {
            max-width: 800px;
            margin: auto;
            background: #fff;
            border-radius: 8px;
            padding: 20px;
            box-shadow: 0 4px 8px rgba(0, 0, 0, 0.1);
        }

        .expert-finder-container h1 {
            text-align: center;
            color: #B9861B;
            font-family: Arial;
        }

        .expert-finder-container .search-box {
            display: flex;
            margin-bottom: 20px;
        }

        .expert-finder-container input[type="text"] {
            flex: 1;
            padding: 10px;
            border: 1px solid #B9861B;
            border-radius: 4px 0 0 4px;
            font-size: 16px;
        }

        .expert-finder-container button {
            padding: 10px 20px;
            font-size: 16px;
            background-color: #B9861B;
            color: #fff;
            border: none;
            border-radius: 0 4px 4px 0;
            cursor: pointer;
        }

        .expert-finder-container button:hover {
            background-color: #B9861B;
        }

        .expert-finder-container .expert-item {
            border: 1px solid #ddd;
            margin-bottom: 10px;
            border-radius: 6px;
            overflow: hidden;
        }

        .expert-finder-container .expert-header {
            padding: 10px 15px;
            background: #B9861B;
            cursor: pointer;
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-family: Arial;
        }

        .expert-finder-container .expert-header h2 {
            margin: 0;
            font-size: 20px;
            color: white;
            font-family: Arial;
        }

        .expert-finder-container .visit-page {
            margin-top: 5px;
            font-size: 14px;
            color: white;
            text-decoration: none;
            display: inline-block; /* Fix for clickable area */
        }

        .expert-finder-container .visit-page:hover {
            text-decoration: underline;
        }

        .expert-finder-container .expert-header .arrow {
            font-size: 12px;
            transition: transform 0.3s;
            color: white;
        }

        .expert-finder-container .arrow.collapsed {
            transform: rotate(0deg);
        }

        .expert-finder-container .arrow.expanded {
            transform: rotate(90deg);
        }

        .expert-finder-container .merits-list {
            display: none;
            padding: 15px;
            background: #fff;
            font-family: Arial;
        }

        .expert-finder-container .merits-list li {
            margin-bottom: 10px;
            font-family: Arial;
        }

        .expert-finder-container .merits-list h3 {
            font-size: 18px; 
            font-weight: bold; 
            margin-bottom: 8px; 
            font-family: Arial;
        }

        .expert-finder-container .merits-list p,
        .expert-finder-container .merits-list a {
            font-size: 14px; 
            margin-bottom: 5px; 
            color: #555;
            text-decoration: none;
            font-family: Arial;
        }

        .expert-finder-container .merits-list a:hover {
            text-decoration: underline;
            color: #0056b3;
            font-family: Arial;
        }
    </style>
    <?php
}
add_action('wp_head', 'expert_finder_styles');