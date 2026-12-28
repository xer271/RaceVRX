// "Replay" in RotorHazard's menu, after Results
document.addEventListener('DOMContentLoaded', () => {
	const results = document.querySelector('#nav-main a[href="/results"]')?.closest('li');
	if (!results || document.querySelector('#nav-main a[href="/replay"]')) return;
	const li = document.createElement('li');
	li.innerHTML = '<a href="/replay">Replay</a>';
	results.after(li);
});
