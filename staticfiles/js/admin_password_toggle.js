(function($) {
    $(document).ready(function() {
        // Add show/hide password toggle to password fields in admin
        $('input[type="password"]').each(function() {
            var $input = $(this);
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
    });
})(django.jQuery);