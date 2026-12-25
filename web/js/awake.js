/** Keeps the screen on, because a phone that locks itself pauses the transfer. The API for it needs HTTPS, which a PC
    in the home network does not have. But no phone locks itself while a video with sound plays, even a black and silent one. */
const video = document.createElement('video');
video.src = '/static/awake.mp4';
video.preload = 'none';
video.playsInline = true;
// Safari does not count a looping video, so it jumps back before it ends.
video.addEventListener('timeupdate', () => { if (video.currentTime > 15) video.currentTime = 0; });

/** Call this in a tap. Safari lets a video start by itself later only when a tap loaded it. */
export const prepareAwake = () => { if (video.paused) video.load(); };

export const stayAwake = () => video.play().catch(() => {}); // then the screen may lock, and sending goes on afterwards

export const allowSleep = () => video.pause();
