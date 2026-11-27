/* "Enable notifications" button on the profile page: asks permission, subscribes, and sends the subscription to the server. */
(() => {
  const button = document.getElementById('pushBtn');
  if (!button) return;
  const message = document.getElementById('pushMsg');
  const csrf = document.cookie.match(/csrftoken=([^;]+)/)?.[1] || '';

  const toBytes = (base64) => {
    const padded = (base64 + '='.repeat((4 - (base64.length % 4)) % 4))
      .replace(/-/g, '+')
      .replace(/_/g, '/');
    return Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
  };

  button.addEventListener('click', async () => {
    try {
      const info = await (await fetch('/push/key/')).json();
      if (!info.enabled)
        return (message.textContent = 'Notifications are not set up on this server yet.');
      if (!('serviceWorker' in navigator) || !('PushManager' in window))
        return (message.textContent = 'This browser does not support notifications.');
      if ((await Notification.requestPermission()) !== 'granted')
        return (message.textContent = 'Permission was not granted.');
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: toBytes(info.key),
      });
      const response = await fetch('/push/subscribe/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
        body: JSON.stringify(subscription.toJSON()),
      });
      message.textContent = response.ok
        ? 'Notifications are on for this device.'
        : 'Could not save.';
    } catch (error) {
      message.textContent = 'Could not enable notifications.';
    }
  });
})();
