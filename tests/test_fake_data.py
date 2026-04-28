from tsfm_lab.data.fake import make_fake_X


def test_make_fake_x_shape():
    X = make_fake_X(T=100, F=4, seed=0)
    assert X.shape == (100, 4)
    assert X.dtype.name == "float32"
