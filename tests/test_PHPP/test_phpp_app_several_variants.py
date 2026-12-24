# -*- Python Version: 3.10 -*-

"""The PHPP export refuses a project with more than one Variant.

See: https://github.com/PH-Tools/PHX/issues/381
"""

import pytest

from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model.ground import PhxSlabOnGrade
from PHX.model.project import PhxVariant
from PHX.PHPP.sheet_io.io_exceptions import SeveralVariantsException
from tests.test_PHPP.test_sheet_io.test_io_u_values_capacity import _single_zone_export


@pytest.mark.parametrize("easyph", [False, True])
@pytest.mark.parametrize("both_have_a_foundation", [False, True])
def test_two_variants_stop_before_the_first_write(easyph: bool, both_have_a_foundation: bool) -> None:
    fake_xl, phpp, phx_project = _single_zone_export(1)
    phpp.easyPh = easyph
    phx_project.variants[0].name = "Tower"
    with phx_project.identity_scope():
        phx_project.add_new_variant(PhxVariant(name="Podium"))
    if both_have_a_foundation:
        # -- The message must name the Variants, not send the user to the Foundations first.
        for variant in phx_project.variants:
            variant.phius_cert.ph_building_data.foundations.append(PhxSlabOnGrade())

    with pytest.raises(
        SeveralVariantsException, match=r"has 2 Variants.*Variant 1 'Tower'; Variant 2 'Podium'"
    ) as error:
        write_phx_project_to_phpp(phpp, phx_project)

    assert "'is_certified' to False on every Building Segment except one" in str(error.value)
    assert fake_xl.written_state() == {}
