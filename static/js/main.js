// Main JavaScript for TheNoir Agent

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
        
        // Add typing animation for the placeholder with cursor effect
        const placeholderText = textarea.getAttribute('placeholder');
        textarea.setAttribute('placeholder', '');
        
        let i = 0;
        const typeWriter = () => {
            if (i < placeholderText.length && document.activeElement !== textarea) {
                textarea.setAttribute('placeholder', placeholderText.substring(0, i + 1) + (i < placeholderText.length ? '|' : ''));
                i++;
                setTimeout(typeWriter, 60);
            } else if (i >= placeholderText.length && document.activeElement !== textarea) {
                textarea.setAttribute('placeholder', placeholderText);
            }
        };
        
        setTimeout(typeWriter, 1500);
    }
    
    // Add button hover effect
    if (submitBtn) {
        submitBtn.addEventListener('mouseover', function() {
            this.style.transform = 'translateY(-3px) scale(1.05)';
            this.style.boxShadow = '0 6px 15px rgba(230, 200, 76, 0.3)';
        });
        
        submitBtn.addEventListener('mouseout', function() {
            this.style.transform = 'translateY(0) scale(1)';
            this.style.boxShadow = '';
        });
    }
});