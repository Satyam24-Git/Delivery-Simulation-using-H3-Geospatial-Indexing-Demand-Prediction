export class ClockManager {
    constructor() {
        this.timeElement = document.getElementById('simulationTime');
        this.elapsedTimeElement = document.getElementById('elapsedTime');
        this.progressElement = document.getElementById('timelineProgress');
        this.startTime = null;
        this.currentTime = null;
        this.endTime = null;
        this.speed = 1.0;
        this.isRunning = false;
        this.lastUpdateTime = null;
        
        // Simple elapsed time tracking
        this.elapsedStartTime = null;
        this.elapsedTime = 0;
        this.elapsedTimeInterval = null;

        // Debug flag
        this.debug = false;
    }

    setTimeRange(startTime, endTime) {
        if (this.debug) console.log('Setting time range:', { startTime, endTime });
        
        try {
            this.startTime = new Date(startTime);
            this.currentTime = new Date(startTime);
            this.endTime = new Date(endTime);
            this.lastUpdateTime = Date.now();
            
            if (this.debug) {
                console.log('Time range set:', {
                    start: this.startTime.toISOString(),
                    current: this.currentTime.toISOString(),
                    end: this.endTime.toISOString()
                });
            }
            
            this.updateDisplay();
        } catch (error) {
            console.error('Error setting time range:', error);
        }
    }

    setSpeed(speed) {
        if (this.debug) console.log('Setting speed:', speed);
        this.speed = speed;
        // Force an immediate display update when speed changes
        if (this.currentTime) {
            this.updateDisplay();
        }
    }

    start() {
        if (!this.isRunning) {
            if (this.debug) console.log('Starting clock');
            this.isRunning = true;
            
            // Start elapsed time counter
            if (!this.elapsedStartTime) {
                this.elapsedStartTime = Date.now();
                this.elapsedTime = 0;
            }
            
            // Update elapsed time every second
            this.elapsedTimeInterval = setInterval(() => {
                if (this.isRunning) {
                    this.elapsedTime = Math.floor((Date.now() - this.elapsedStartTime) / 1000);
                    this.updateElapsedTimeDisplay();
                }
            }, 1000);
            
            this.updateDisplay();
        }
    }

    pause() {
        if (this.debug) console.log('Pausing clock');
        this.isRunning = false;
        if (this.elapsedTimeInterval) {
            clearInterval(this.elapsedTimeInterval);
            this.elapsedTimeInterval = null;
        }
    }

    reset() {
        if (this.debug) console.log('Resetting clock');
        if (this.startTime) {
            this.currentTime = new Date(this.startTime);
        }
        // Reset elapsed time
        this.elapsedStartTime = null;
        this.elapsedTime = 0;
        this.lastUpdateTime = null;
        if (this.elapsedTimeInterval) {
            clearInterval(this.elapsedTimeInterval);
            this.elapsedTimeInterval = null;
        }
        this.updateDisplay();
    }

    formatTime(totalSeconds) {
        const hours = Math.floor(totalSeconds / 3600);
        const minutes = Math.floor((totalSeconds % 3600) / 60);
        const seconds = Math.floor(totalSeconds % 60);
        return `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
    }

    updateElapsedTimeDisplay() {
        if (this.debug) console.log('Updating elapsed time:', this.elapsedTime);
        this.elapsedTimeElement.textContent = this.formatTime(this.elapsedTime);
    }

    updateDisplay() {
        try {
            // Update simulation time display
            if (this.currentTime) {
                const hours = this.currentTime.getHours().toString().padStart(2, '0');
                const minutes = this.currentTime.getMinutes().toString().padStart(2, '0');
                const seconds = this.currentTime.getSeconds().toString().padStart(2, '0');
                const timeString = `${hours}:${minutes}:${seconds}`;
                
                if (this.debug) {
                    console.log('Updating simulation time display:', {
                        time: timeString,
                        currentTime: this.currentTime.toISOString(),
                        speed: this.speed
                    });
                }
                
                this.timeElement.textContent = timeString;
                
                // Update progress bar
                if (this.startTime && this.endTime) {
                    const totalDuration = this.endTime - this.startTime;
                    const elapsed = this.currentTime - this.startTime;
                    const progress = (elapsed / totalDuration) * 100;
                    const clampedProgress = Math.min(100, Math.max(0, progress));
                    
                    if (this.debug) {
                        console.log('Updating progress bar:', {
                            totalDuration,
                            elapsed,
                            progress: clampedProgress
                        });
                    }
                    
                    this.progressElement.style.width = `${clampedProgress}%`;
                }
            } else {
                if (this.debug) console.log('No current time, displaying 00:00:00');
                this.timeElement.textContent = '00:00:00';
                this.progressElement.style.width = '0%';
            }

            // Update elapsed time display
            this.updateElapsedTimeDisplay();
        } catch (error) {
            console.error('Error updating display:', error);
        }
    }
} 