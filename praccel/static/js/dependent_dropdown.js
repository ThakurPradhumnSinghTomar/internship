(function ($) {
    $(document).ready(function () {
        function updateDropdown(url, data, targetField) {
            $.ajax({
                url: url,
                data: data,
                success: function (response) {
                    var $dropdown = $(targetField);
                    $dropdown.empty();
                    $dropdown.append('<option value="">---------</option>');

                    $.each(response, function (index, item) {
                        $dropdown.append('<option value="' + item.id + '">' + item.name + '</option>');
                    });
                }
            });
        }

        // Handle school change
        $("#id_school").change(function () {
            var schoolId = $(this).val();
            if (schoolId) {
                updateDropdown("/admin/get-school-branches/", { school_id: schoolId }, "#id_school_branch");
            }
        });

        // Handle school branch change
        $("#id_school_branch").change(function () {
            var branchId = $(this).val();
            if (branchId) {
                updateDropdown("/admin/get-sections/", { branch_id: branchId }, "#id_section");
            }
        });
    });
})(django.jQuery);
