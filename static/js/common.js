// Common JavaScript functionality for NoirAgent

document.addEventListener('DOMContentLoaded', function() {
    // Add animation to the logo
    const logoImg = document.querySelector('.logo-img');
    if (logoImg) {
        logoImg.addEventListener('mouseover', function() {
            this.style.transform = 'scale(1.2) rotate(20deg)';
            this.style.transition = 'transform 0.3s ease';
        });
        
        logoImg.addEventListener('mouseout', function() {
            this.style.transform = 'scale(1) rotate(0deg)';
        });
    }
});