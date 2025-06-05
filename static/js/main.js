// Main JavaScript for NoirAgent

document.addEventListener('DOMContentLoaded', function() {
    // Main page initialization code
    const textarea = document.getElementById('user_input');
    const submitBtn = document.querySelector('input[type="submit"]');
    
    if (textarea) {
        // Add focus effects
        textarea.addEventListener('focus', function() {
            this.parentElement.classList.add('form-focused');
        });
        
        textarea.addEventListener('blur', function() {
            this.parentElement.classList.remove('form-focused');
        });
        
        // Add typing animation for the placeholder
        const placeholderText = textarea.getAttribute('placeholder');
        textarea.setAttribute('placeholder', '');
        
        let i = 0;
        const typeWriter = () => {
            if (i < placeholderText.length && document.activeElement !== textarea) {
                textarea.setAttribute('placeholder', placeholderText.substring(0, i + 1));
                i++;
                setTimeout(typeWriter, 50);
            }
        };
        
        setTimeout(typeWriter, 1500);
    }
    
    // Add button hover effect
    if (submitBtn) {
        submitBtn.addEventListener('mouseover', function() {
            this.style.transform = 'translateY(-3px)';
        });
        
        submitBtn.addEventListener('mouseout', function() {
            this.style.transform = 'translateY(0)';
        });
    }
});