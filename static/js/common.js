// Common JavaScript functionality for TheNoir Agent

document.addEventListener('DOMContentLoaded', function() {
    // Add animation to the logo
    const logoImg = document.querySelector('.logo-img');
    if (logoImg) {
        logoImg.addEventListener('mouseover', function() {
            this.style.transform = 'scale(1.2) rotate(15deg)';
            this.style.transition = 'all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)';
            this.style.filter = 'drop-shadow(0 0 8px var(--accent-color))';
        });
        
        logoImg.addEventListener('mouseout', function() {
            this.style.transform = 'scale(1) rotate(0deg)';
            this.style.filter = 'none';
        });
    }
});