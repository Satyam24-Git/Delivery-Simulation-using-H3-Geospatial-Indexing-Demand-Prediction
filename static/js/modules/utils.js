// Utility functions for distance calculations and time formatting
export function calculateDistance(lat1, lon1, lat2, lon2) {
    const R = 6371; // Earth's radius in km
    const dLat = toRad(lat2 - lat1);
    const dLon = toRad(lon2 - lon1);
    const a = 
        Math.sin(dLat/2) * Math.sin(dLat/2) +
        Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * 
        Math.sin(dLon/2) * Math.sin(dLon/2);
    const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
    return R * c;
}

export function toRad(degrees) {
    return degrees * (Math.PI/180);
}

export function createTimelineItem(event, timestamp, platform) {
    return `
        <div class="timeline-item" data-platform="${platform?.toLowerCase()}">
            <div class="timeline-dot"></div>
            <div>${event}</div>
            <div class="timeline-time">${new Date(timestamp).toLocaleTimeString()}</div>
        </div>
    `;
}

export function updateSimulationTime(timestamp, timeElement, progressElement) {
    if (!timestamp) {
        timeElement.textContent = '00:00:00';
        progressElement.style.width = '0%';
        return;
    }
    
    let date = new Date(timestamp);
    
    if (isNaN(date.getTime())) {
        console.error('Invalid timestamp:', timestamp);
        timeElement.textContent = '00:00:00';
        progressElement.style.width = '0%';
        return;
    }

    const hours = date.getHours();
    const minutes = date.getMinutes();
    const seconds = date.getSeconds();
    
    const timeString = [hours, minutes, seconds]
        .map(v => v < 10 ? "0" + v : v)
        .join(":");
    
    timeElement.textContent = timeString;
    
    const totalSecondsInHour = 3600;
    const currentSeconds = (minutes * 60) + seconds;
    const progress = (currentSeconds / totalSecondsInHour) * 100;
    
    const clampedProgress = Math.min(Math.max(progress, 0), 100);
    progressElement.style.width = `${clampedProgress}%`;
} 