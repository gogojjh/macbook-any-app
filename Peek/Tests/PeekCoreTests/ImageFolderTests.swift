import Foundation
import Testing
@testable import PeekCore

@Suite struct ImageFolderTests {
    @Test func sortsLikeFinderAndSkipsOtherFiles() throws {
        let dir = try makeTempDirectory(files: ["img10.jpg", "img2.png", "notes.txt", ".hidden.jpg", "img1.HEIC"])
        try FileManager.default.createDirectory(at: dir.appendingPathComponent("sub.jpg"), withIntermediateDirectories: false)
        let folder = try ImageFolder(opening: dir)
        #expect(folder.files.map(\.lastPathComponent) == ["img1.HEIC", "img2.png", "img10.jpg"])
        #expect(folder.currentIndex == 0)
    }

    @Test func openingAFileSelectsIt() throws {
        let dir = try makeTempDirectory(files: ["a.jpg", "b.jpg", "c.jpg"])
        let folder = try ImageFolder(opening: dir.appendingPathComponent("b.jpg"))
        #expect(folder.currentIndex == 1)
        #expect(folder.current?.lastPathComponent == "b.jpg")
        #expect(folder.titleText == "b.jpg（2 / 3）")
    }

    @Test func emptyFolderThrows() throws {
        let dir = try makeTempDirectory(files: ["readme.md"])
        #expect(throws: ImageFolderError.noImages) { try ImageFolder(opening: dir) }
    }

    @Test func nextAndPreviousStopAtTheEnds() throws {
        var folder = try ImageFolder(opening: try makeTempDirectory(files: ["a.jpg", "b.jpg"]))
        // #expect 里不能直接调用 mutating 方法，先把结果存下来。
        let movedBeforeStart = folder.previous()
        let movedForward = folder.next()
        let movedPastEnd = folder.next()
        #expect(!movedBeforeStart && movedForward && !movedPastEnd)
        #expect(folder.currentIndex == 1)
        let movedBack = folder.previous()
        #expect(movedBack && folder.currentIndex == 0)
        let selectedMissing = folder.select(5)
        let selectedSecond = folder.select(1)
        #expect(!selectedMissing && selectedSecond && folder.currentIndex == 1)
    }

    @Test func neighborsAreThePreviousAndNextFiles() throws {
        let dir = try makeTempDirectory(files: ["a.jpg", "b.jpg", "c.jpg"])
        var folder = try ImageFolder(opening: dir)
        #expect(folder.neighbors.map(\.lastPathComponent) == ["b.jpg"])
        folder.next()
        #expect(folder.neighbors.map(\.lastPathComponent) == ["a.jpg", "c.jpg"])
    }

    @Test func removingCurrentShowsNextThenPrevious() throws {
        let dir = try makeTempDirectory(files: ["a.jpg", "b.jpg", "c.jpg"])
        var folder = try ImageFolder(opening: dir.appendingPathComponent("b.jpg"))
        folder.remove(at: 1)
        #expect(folder.current?.lastPathComponent == "c.jpg")
        folder.remove(at: 1)
        #expect(folder.current?.lastPathComponent == "a.jpg")
        folder.remove(at: 0)
        #expect(folder.isEmpty)
        #expect(folder.current == nil)
    }

    @Test func removingAnEarlierFileKeepsTheCurrentOne() throws {
        let dir = try makeTempDirectory(files: ["a.jpg", "b.jpg", "c.jpg"])
        var folder = try ImageFolder(opening: dir.appendingPathComponent("c.jpg"))
        folder.remove(at: 0)
        #expect(folder.current?.lastPathComponent == "c.jpg")
    }

    @Test func renameMovesTheFileAndKeepsItCurrent() throws {
        let dir = try makeTempDirectory(files: ["a.jpg", "b.jpg", "c.jpg"])
        var folder = try ImageFolder(opening: dir.appendingPathComponent("a.jpg"))
        let url = try folder.rename(at: 0, to: "z.jpg")
        #expect(url.lastPathComponent == "z.jpg")
        #expect(FileManager.default.fileExists(atPath: url.path))
        #expect(!FileManager.default.fileExists(atPath: dir.appendingPathComponent("a.jpg").path))
        #expect(folder.files.map(\.lastPathComponent) == ["b.jpg", "c.jpg", "z.jpg"])
        #expect(folder.current?.lastPathComponent == "z.jpg")
    }

    @Test func renameAppendsTheOldExtension() throws {
        let dir = try makeTempDirectory(files: ["a.jpg"])
        var folder = try ImageFolder(opening: dir)
        let url = try folder.rename(at: 0, to: "  holiday  ")
        #expect(url.lastPathComponent == "holiday.jpg")
    }

    @Test func renameRejectsExistingNames() throws {
        let dir = try makeTempDirectory(files: ["a.jpg", "b.jpg"])
        // 不在列表里、但磁盘上已存在的同名项（这里是一个文件夹）也算冲突。
        try FileManager.default.createDirectory(at: dir.appendingPathComponent("d.jpg"), withIntermediateDirectories: false)
        var folder = try ImageFolder(opening: dir)
        #expect(throws: ImageFolderError.nameAlreadyExists) { try folder.rename(at: 0, to: "B.jpg") }
        #expect(throws: ImageFolderError.nameAlreadyExists) { try folder.rename(at: 0, to: "d") }
        #expect(FileManager.default.fileExists(atPath: dir.appendingPathComponent("a.jpg").path))
    }

    @Test func renameRejectsInvalidNames() throws {
        var folder = try ImageFolder(opening: try makeTempDirectory(files: ["a.jpg"]))
        for bad in ["", "   ", "x/y", "x:y", ".secret"] {
            #expect(throws: ImageFolderError.invalidName) { try folder.rename(at: 0, to: bad) }
        }
    }

    @Test func refreshPicksUpChangesAndKeepsCurrent() throws {
        let dir = try makeTempDirectory(files: ["b.jpg", "c.jpg"])
        var folder = try ImageFolder(opening: dir.appendingPathComponent("c.jpg"))
        try Data("x".utf8).write(to: dir.appendingPathComponent("a.jpg"))
        folder.refresh()
        #expect(folder.count == 3)
        #expect(folder.current?.lastPathComponent == "c.jpg")
        try FileManager.default.removeItem(at: dir.appendingPathComponent("c.jpg"))
        folder.refresh()
        #expect(folder.current?.lastPathComponent == "b.jpg")
    }
}
