(function($) {
    $(document).ready(function() {
        // Function to add show/hide password toggle to password fields
        function addPasswordToggle() {
            $('input[type="password"]').each(function() {
                var $input = $(this);
                
                // Skip if already processed
                if ($input.next('.toggle-password').length > 0) {
                    return;
                }
                
                var $toggleButton = $('<button type="button" class="btn btn-sm btn-outline-secondary toggle-password" style="position: absolute; right: 10px; top: 50%; transform: translateY(-50%); z-index: 2;">👁️</button>');
                var $inputGroup = $('<div class="password-input-group" style="position: relative; display: inline-block; width: 100%;"></div>');
                
                // Wrap the input with the input group div
                $input.wrap($inputGroup);
                
                // Add the toggle button
                $input.after($toggleButton);
                
                // Toggle password visibility
                $toggleButton.click(function() {
                    if ($input.attr('type') === 'password') {
                        $input.attr('type', 'text');
                        $toggleButton.text('🔒');
                    } else {
                        $input.attr('type', 'password');
                        $toggleButton.text('👁️');
                    }
                });
            });
        }
        
        // Initial run
        addPasswordToggle();
        
        // Re-run when content might be loaded dynamically (e.g., in modals)
        $(document).on('DOMNodeInserted', function() {
            setTimeout(addPasswordToggle, 100);
        });
    });
})(django.jQuery);