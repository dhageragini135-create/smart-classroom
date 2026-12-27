
document.addEventListener("DOMContentLoaded", () => {
    const enableButton = document.getElementById("enableNotifications");
    const statusDiv = document.getElementById("notificationStatus");
    const upcomingDiv = document.getElementById("upcoming");
    const dateInput = document.querySelector('input[type="date"]');

    const reminderMinutes = [5, 3, 2];
    const notified = new Set();

    let audioContext = null;
    let remindersEnabled = false;

    // Register service worker
    if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register("/service-worker.js")
            .then(() => console.log("Service Worker registered"))
            .catch(error => console.error("Service Worker error:", error));
    }

    // Play reminder sound
    function playSound() {
        try {
            if (!audioContext) {
                audioContext = new (window.AudioContext || window.webkitAudioContext)();
            }

            if (audioContext.state === "suspended") {
                audioContext.resume();
            }

            const oscillator = audioContext.createOscillator();
            const gain = audioContext.createGain();

            oscillator.connect(gain);
            gain.connect(audioContext.destination);

            oscillator.frequency.value = 800;
            gain.gain.value = 0.2;

            oscillator.start();
            oscillator.stop(audioContext.currentTime + 0.5);
        } catch (error) {
            console.error("Sound error:", error);
        }
    }

    // Show desktop notification
    async function showNotification(title, message) {
        if (Notification.permission !== "granted") return;

        try {
            const registration = await navigator.serviceWorker.ready;

            await registration.showNotification(title, {
                body: message,
                icon: "/static/icons/icon-192.png",
                badge: "/static/icons/icon-192.png",
                tag: title + message,
                renotify: false
            });
        } catch (error) {
            console.error("Notification error:", error);
        }
    }

    // Enable notifications
    if (enableButton) {
        enableButton.addEventListener("click", async () => {
            if (!("Notification" in window)) {
                if (statusDiv) statusDiv.textContent =
                    "This browser does not support notifications.";
                return;
            }

            const permission = await Notification.requestPermission();

            if (permission === "granted") {
                remindersEnabled = true;

                if (statusDiv) {
                    statusDiv.textContent = "Notifications enabled successfully!";
                }

                playSound();
                checkLectures();
            } else {
                if (statusDiv) {
                    statusDiv.textContent = "Please allow notifications in browser settings.";
                }
            }
        });
    }

    // Read lectures from weekly timetable
    function getLectures() {
        const rows = document.querySelectorAll("[data-lecture]");
        const lectures = [];

        rows.forEach(row => {
            lectures.push({
                id: row.dataset.id || "",
                subject: row.dataset.subject || "Lecture",
                start: row.dataset.start || "",
                end: row.dataset.end || "",
                room: row.dataset.room || "",
                batch: row.dataset.batch || ""
            });
        });

        return lectures;
    }

    function checkLectures() {
        if (!remindersEnabled || !dateInput) return;

        const today = new Date();
        const selectedDate = dateInput.value;

        const todayString =
            today.getFullYear() + "-" +
            String(today.getMonth() + 1).padStart(2, "0") + "-" +
            String(today.getDate()).padStart(2, "0");

        if (selectedDate !== todayString) {
            if (upcomingDiv) {
                upcomingDiv.textContent = "Select today's date to receive reminders.";
            }
            return;
        }

        const lectures = getLectures();
        let nextLecture = null;
        let nearestTime = Infinity;

        lectures.forEach((lecture, index) => {
            if (!lecture.start) return;

            const parts = lecture.start.split(":");
            if (parts.length < 2) return;

            const lectureTime = new Date();
            lectureTime.setHours(Number(parts[0]), Number(parts[1]), 0, 0);

            const secondsLeft = Math.floor((lectureTime - today) / 1000);

            if (secondsLeft > 0 && secondsLeft < nearestTime) {
                nearestTime = secondsLeft;
                nextLecture = lecture;
            }

            reminderMinutes.forEach(minutes => {
                const targetSeconds = minutes * 60;
                const key = `${selectedDate}-${index}-${minutes}`;

                if (
                    secondsLeft <= targetSeconds &&
                    secondsLeft > targetSeconds - 6 &&
                    !notified.has(key)
                ) {
                    notified.add(key);

                    const message =
                        `${lecture.subject} starts in ${minutes} minutes. ` +
                        `Room: ${lecture.room || "Not specified"}`;

                    showNotification("Upcoming Lecture", message);
                    playSound();
                }
            });
        });

        if (upcomingDiv) {
            if (nextLecture) {
                const mins = Math.ceil(nearestTime / 60);
                upcomingDiv.textContent =
                    `Next lecture: ${nextLecture.subject} in ${mins} minutes.`;
            } else {
                upcomingDiv.textContent = "No more upcoming lectures today.";
            }
        }
    }

    // Check every 5 seconds
    setInterval(checkLectures, 5000);
});