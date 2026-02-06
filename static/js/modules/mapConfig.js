// Map configuration and initialization
export function initializeMap() {
    const map = L.map('map', {
        zoomControl: true,
        center: [18.5204, 73.8567],
        zoom: 13
    });

    // Add tile layer
    L.tileLayer('https://tiles.stadiamaps.com/tiles/alidade_smooth_dark/{z}/{x}/{y}{r}.png', {
        maxZoom: 20,
        attribution: '&copy; <a href="https://stadiamaps.com/">Stadia Maps</a>, &copy; <a href="https://openmaptiles.org/">OpenMapTiles</a> &copy; <a href="http://openstreetmap.org">OpenStreetMap</a> contributors'
    }).addTo(map);

    // Add scale control
    L.control.scale({
        metric: true,
        imperial: false,
        position: 'bottomleft',
        className: 'map-scale'
    }).addTo(map);

    return map;
}

export const darkStores = [
    // Zepto darkstores
    { "id": "1", "platform": "zepto", "name": "Koregaon Park", "lat": 18.5329568, "lng": 73.8846082 },
    { "id": "2", "platform": "zepto", "name": "Vimannagar", "lat": 18.5667556, "lng": 73.9048356 },
    { "id": "3", "platform": "zepto", "name": "Keshavnagar", "lat": 18.5339122, "lng": 73.9424575 },
    { "id": "4", "platform": "zepto", "name": "Dhanori", "lat": 18.5890741, "lng": 73.8880417 },
    { "id": "5", "platform": "zepto", "name": "Lohgaon", "lat": 18.6003751, "lng": 73.9093084 },
    { "id": "6", "platform": "zepto", "name": "Wagholi", "lat": 18.5839312, "lng": 73.9994580 },
    { "id": "7", "platform": "zepto", "name": "Wagholi Gagan Adira", "lat": 18.550436, "lng": 73.9171615 },
    
    // Blinkit darkstores
    { "id": "8", "platform": "blinkit", "name": "Bundgarden", "lat": 18.5322809, "lng": 73.8759195 },
    { "id": "9", "platform": "blinkit", "name": "Vimannagar", "lat": 18.5653894, "lng": 73.9139111 },
    { "id": "10", "platform": "blinkit", "name": "Kharadi", "lat": 18.5623787, "lng": 73.9492079 },
    { "id": "11", "platform": "blinkit", "name": "Dhanori", "lat": 18.589032, "lng": 73.8880427 },
    { "id": "12", "platform": "blinkit", "name": "Wagholi", "lat": 18.5839312, "lng": 73.9994580 },
    { "id": "13", "platform": "blinkit", "name": "Vadgaon Sheri", "lat": 18.5512070, "lng": 73.9309760 },
    { "id": "14", "platform": "blinkit", "name": "Wagholi Gagan Adira", "lat": 18.5504360, "lng": 73.9171615 },
    { "id": "15", "platform": "blinkit", "name": "Phursungi IT Park", "lat": 18.4876490, "lng": 73.9526750 },
    
    // Instamart darkstores
    { "id": "16", "platform": "instamart", "name": "Kharadi", "lat": 18.5623787, "lng": 73.9492079 },
    { "id": "17", "platform": "instamart", "name": "Good Will Lohgaon", "lat": 18.5960357, "lng": 73.9078585 },
    { "id": "18", "platform": "instamart", "name": "Manjari", "lat": 18.5258372, "lng": 73.9585905 },
    { "id": "19", "platform": "instamart", "name": "Amanora", "lat": 18.520752, "lng": 73.935806 },
    { "id": "20", "platform": "instamart", "name": "Vadgaon Sheri", "lat": 18.551207, "lng": 73.930976 },
    { "id": "21", "platform": "instamart", "name": "Airport Road", "lat": 18.5756584, "lng": 73.9129368 },
    { "id": "22", "platform": "instamart", "name": "Kalyaninagar", "lat": 18.5507651, "lng": 73.9045824 },
    { "id": "23", "platform": "instamart", "name": "Wagholi", "lat": 18.583931, "lng": 73.999458 },
    { "id": "24", "platform": "instamart", "name": "Alfa Homes", "lat": 18.5845591, "lng": 73.9700024 }
]; 