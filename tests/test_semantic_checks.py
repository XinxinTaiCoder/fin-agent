from src.risk.semantic_scan import numbers_in_source, quote_in_source, to_simplified

SOURCE = """We rely on suppliers such as
Panasonic and CATL for cells.  Gross carrying amount (RMB'000) 12,331,953
14,925,006 and the gearing ratio was 25% and -36% respectively."""


def test_quote_matches_across_pdf_line_breaks():
    assert quote_in_source("rely on suppliers such as Panasonic", SOURCE)
    assert quote_in_source("We rely ... CATL for cells", SOURCE)


def test_paraphrased_or_empty_quote_is_rejected():
    assert not quote_in_source("We depend on Panasonic", SOURCE)
    assert not quote_in_source("...", SOURCE)


def test_altered_number_in_description_is_caught():
    assert numbers_in_source("账面金额为人民币14,925,006千元，资本负债比率25%", SOURCE)
    assert not numbers_in_source("账面金额为人民币14,925,000千元", SOURCE)
    assert numbers_in_source("没有数字的描述", SOURCE)


def test_traditional_chinese_is_converted():
    assert to_simplified("審計機構出具了無保留意見，人民幣59,136百萬元") == "审计机构出具了无保留意见，人民币59,136百万元"


if __name__ == "__main__":
    test_traditional_chinese_is_converted()
    test_quote_matches_across_pdf_line_breaks()
    test_paraphrased_or_empty_quote_is_rejected()
    test_altered_number_in_description_is_caught()
    print("all tests passed")
