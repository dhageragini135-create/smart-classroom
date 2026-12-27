
self.addEventListener("install", (event) => {
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(self.clients.claim());
});

// Receive push notifications
self.addEventListener("push", (event) => {

    let data = {
        title: "Smart Classroom",
        body: "Your next lecture is approaching!"
    };

    if (event.data) {
        try {
            data = event.data.json();
        } catch (error) {
            data.body = event.data.text();
        }
    }

    event.waitUntil(
        self.registration.showNotification(data.title, {
            body: data.body,
            icon: "/static/icons/icon-192.png",
            badge: "/static/icons/icon-192.png",
            data: {
                url: "/"
            }
        })
    );
});

// When user clicks notification
self.addEventListener("notificationclick", (event) => {

    event.notification.close();

    event.waitUntil(
        clients.openWindow(
            event.notification.data.url || "/"
        )
    );
});

